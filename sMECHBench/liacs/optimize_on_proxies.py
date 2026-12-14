import inspect
import os
import shutil
import sys
import warnings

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
    dims = [5, 10, 20]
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
            proxies = analyzer.get_podium_median_worst(total)

            for optimizer_name in optimizers:  # 6
                print("---------------------------------\n")
                print(f"RUNNING SEED {seed} | {dim_key} | {fid_key} | OPTIMIZER {optimizer_name}\n")
                print("---------------------------------\n")

                for ranking in proxies:  # podium, median, worst
                    for _, proxy_row in ranking.iterrows():  # 1, 2, 3 -> 9 total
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
