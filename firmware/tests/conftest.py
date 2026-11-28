def pytest_configure(config):
    config.addinivalue_line("markers", "slow: long host runs (the hero over TCP, the 20-chime T25 set)")
