"""Todo teste declara os requisitos que cobre (`@pytest.mark.rf`); a coleta para se algum não declarar."""

import pytest


def pytest_collection_modifyitems(items):
    sem_requisito = [item.nodeid for item in items if item.get_closest_marker("rf") is None]
    if sem_requisito:
        raise pytest.UsageError("teste sem @pytest.mark.rf: " + ", ".join(sem_requisito))
