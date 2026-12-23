from sobrevida import config


def test_constants_are_consistent():
    assert set(config.TRAIN_YEARS).isdisjoint(config.TEST_YEARS)
    assert max(config.TRAIN_YEARS) < min(config.TEST_YEARS)
    assert all(t < config.TAU for t in config.EVAL_TIMES)
    assert {config.EVENT_CENSORED, config.EVENT_DEATH, config.EVENT_DISCHARGE} == {0, 1, 2}


def test_grid_stops_before_tau():
    assert config.GRID[0] == 1.0 and config.GRID[-1] < config.TAU
    assert set(config.EVAL_TIMES) <= set(config.GRID) and config.CALIB_TIME in config.GRID
