from optimizers.maria_laura.wrapper import Py_CMA_ES_Wrapper, turbo1Wrapper, BO_botorchWrapper, BAxUS_botorchWrapper
from optimizers.maria_laura.wrapper import wrapopt
from optimizers.modde.modularde import ModularDE
from optimizers.modde.parameters import Parameters
from optimizers.jacob.algorithms.one_plus_one_es import OnePlusOneES
from optimizers.DE_wrapper import DE
from optimizers.OnePlusOneES_wrapper import OnePlusOneESWrapper


def instantiate_optimizer(obj_function, dim, optimizer_name, SEED):
    ub = 5
    lb = -5
    budget = 30 * dim
    doe_size = 3 * dim

    if optimizer_name == 'cmaes':
        return Py_CMA_ES_Wrapper(obj_function, dim, ub, lb, budget, SEED)

    if optimizer_name == 'turbo1':
        return turbo1Wrapper(obj_function, dim, ub, lb, budget, doe_size, SEED)

    if optimizer_name == 'botorch':
        return BO_botorchWrapper(obj_function, dim, ub, lb, budget, doe_size, SEED)

    if optimizer_name == 'baxus':
        return BAxUS_botorchWrapper(obj_function, dim, ub, lb, budget, doe_size, SEED)

    if optimizer_name == 'de':
        return DE(obj_function, dim, ub, lb)

    if optimizer_name == 'one_plus_one':
        return OnePlusOneESWrapper(obj_function, budget)