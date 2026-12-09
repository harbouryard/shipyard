import shipyard_contracts


def test_package_imports() -> None:
    assert shipyard_contracts.__name__ == "shipyard_contracts"
