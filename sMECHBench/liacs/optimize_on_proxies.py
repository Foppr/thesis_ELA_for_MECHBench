import inspect
import os
import shutil
import sys
import warnings
import glob
import json

sys.path.append('..')
sys.path.append('../..')
sys.path.append('../../LLaMEA_ELA')

import gpytorch
import ioh
import matplotlib
matplotlib.use('Agg')
import numpy as np

from main_analysis import instantiate_optimizer
from process_results import LLaMEAAnalyzer


def is_run_complete(out_dir: str, expected_evals: int) -> bool:
    json_files = glob.glob(os.path.join(out_dir, "IOHprofiler_*.json"))
    if not json_files:
        return False
    try:
        with open(json_files[0], "r", encoding="utf-8") as jf:
            data = json.load(jf)
        actual_evals = sum(
            r.get("evals", 0)
            for sc in data.get("scenarios", [])
            for r in sc.get("runs", [])
        )
        return actual_evals >= expected_evals
    except Exception:
        dat_files = glob.glob(os.path.join(out_dir, "data_*", "*.dat"))
        if not dat_files:
            return False
        with open(dat_files[0], "r", encoding="utf-8", errors="ignore") as df:
            return sum(1 for line in df if line and line[0].isdigit()) >= expected_evals


def load_bbob_analyzer(base_dir):
    """Loads LLaMEAAnalyzer compatibly with either log_dir or load_logs(base_dir)."""
    init_params = inspect.signature(LLaMEAAnalyzer.__init__).parameters
    if 'log_dir' in init_params:
        analyzer = LLaMEAAnalyzer(log_dir=base_dir, save_folder_name='llamea_graphs')
        analyzer.load_logs()
    else:
        analyzer = LLaMEAAnalyzer(save_folder_name='llamea_graphs')
        analyzer.load_logs(base_dir)
    return analyzer


def main():
    dims = [20]
    fids = [1, 6, 10, 15, 20]
    optimizers = ['cmaes', 'de', 'one_plus_one', 'turbo1', 'botorch', 'baxus']
    seed = int(os.environ.get("SEED", 1312))

    # Path relative to sMECHBench/liacs/
    base_dir = os.path.join('..', '..', 'LLaMEA_ELA', 'LLaMEA_results', 'BBOB')

    print(f'\n\n### SEED {seed} ###\n\n')
    analyzer = load_bbob_analyzer(base_dir)
    log = analyzer.log

    total_runs = len(dims) * len(fids) * len(optimizers) * 9  # 810 per seed
    i = 0

    for dim in dims:  # 3
        dim_key = f'dim{dim}'

        def dummy_optimum(instance, n_variables, _dim=dim):
            return ioh.RealSolution(x=[0] * _dim, y=-1e10)

        for fid in fids:  # 5
            fid_key = f'fid{fid}'
            total = log[dim_key][fid_key][f'{fid_key}_total']
            proxies = analyzer.get_podium_median_worst(total, dim=dim)

            for optimizer_name in optimizers:  # 6
                print("---------------------------------\n")
                print(f"RUNNING SEED {seed} | {dim_key} | {fid_key} | OPTIMIZER {optimizer_name}\n")
                print("---------------------------------\n")

                for _, proxy_row in proxies.iterrows():  # pod1..3, med1..3, worst1..3 -> 9 total
                    i += 1
                    standing = proxy_row['standing']
                    print(f'Starting run on {dim_key}/{fid_key}/{standing} --- {i} / {total_runs}')

                    name = proxy_row['name']
                    code = proxy_row['code']
                    try:
                        local_ns = {'np': np}
                        exec(code, local_ns)
                        proxy_class = local_ns[name]
                        proxy_instance = proxy_class(dim=dim)
                        f = proxy_instance.f
                    except Exception as e:
                        with open('errors_algo_runs.txt', 'a') as errors:
                            line = (
                                f'{dim_key} | {fid_key} | {seed} | {optimizer_name} | {standing} '
                                f'FAILED TO INSTANTIATE PROXY --- {type(e)}: {e}\n'
                            )
                            errors.write(line)
                            print(line)
                        continue

                    f_wrapped = ioh.wrap_problem(
                        f,
                        name=f"{dim_key}_{fid_key}_seed{seed}_{standing}_opt{optimizer_name}",
                        optimization_type=ioh.OptimizationType.MIN,
                        lb=-5,
                        ub=5,
                        dimension=dim,
                        calculate_objective=dummy_optimum,
                    )

                    logger_root = f'analysis/logger_data/BBOB_proxies/seed{seed}/{dim_key}/{fid_key}/{standing}'
                    existing_out = os.path.join(logger_root, optimizer_name)

                    if is_run_complete(existing_out, 30 * dim):
                        print(
                            f'Skipping already completed {dim_key}/{fid_key}/{standing}/{optimizer_name} --- {i} / {total_runs}')
                        continue

                    if os.path.exists(existing_out):
                        shutil.rmtree(existing_out)

                    logger = ioh.logger.Analyzer(
                        root=logger_root,
                        folder_name=f"{optimizer_name}",
                        algorithm_name=f"{optimizer_name}_bbob_proxy",
                        store_positions=True,
                        triggers=[ioh.logger.trigger.ALWAYS],
                    )

                    f_wrapped.attach_logger(logger)
                    optimizer = instantiate_optimizer(f_wrapped, dim, optimizer_name, seed)

                    try:
                        optimizer.run()
                    except Exception as e:
                        with open('errors_algo_runs.txt', 'a') as errors:
                            line = (
                                f'{dim_key} | {fid_key} | {seed} | {optimizer_name} | {standing} '
                                f'RAN INTO AN ERROR --- {type(e)}: {e}\n'
                            )
                            errors.write(line)
                            print(line)

                    logger.close()


if __name__ == "__main__":
    warnings.filterwarnings("ignore")

    # Protect GPyTorch against Cholesky failures on rugged proxies (botorch / turbo1 / baxus)
    with gpytorch.settings.cholesky_jitter(1e-3), gpytorch.settings.cholesky_max_tries(6):
        main()
