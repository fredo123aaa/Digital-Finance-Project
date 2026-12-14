import numpy as np
import pandas as pd
from signal_backtest import make_signal_data, backtest_signals, FEATURES


def prices():
    rng = np.random.default_rng(4)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .015, 180))), index=pd.date_range('2020-01-01', periods=180))


def test_unknown_last_label_is_excluded_and_targets_are_future_returns():
    close = prices()
    data = make_signal_data(close)
    assert close.index[-1] not in data.index
    expected = close.pct_change(fill_method=None).shift(-1).loc[data.index]
    np.testing.assert_allclose(data.Next_Return, expected)


def test_only_holdout_is_predicted_and_costs_include_liquidation():
    close = prices()
    data = make_signal_data(close)
    model, test, accuracy = backtest_signals(close, fee_bps=12)
    split = int(len(data) * .8)
    assert test.index.equals(data.iloc[split:].index)
    # A tree counts training samples at its root, including the purged boundary.
    assert model.tree_.n_node_samples[0] == split - 1
    positions = test.Predicted_Signal.to_numpy()
    turnover = np.abs(np.diff(np.r_[0, positions, 0]))
    expected = positions * test.Next_Return.to_numpy() - turnover[:-1] * .0012
    expected[-1] -= turnover[-1] * .0012
    np.testing.assert_allclose(test.Strategy_Return, expected)
    np.testing.assert_allclose(test.Strategy_Wealth, np.cumprod(1 + expected))
    assert 0 <= accuracy <= 1


def test_future_suffix_cannot_change_training_features_or_labels():
    close = prices()
    changed = close.copy()
    changed.iloc[-20:] *= 3
    a, b = make_signal_data(close), make_signal_data(changed)
    pd.testing.assert_frame_equal(a.iloc[:100], b.iloc[:100])
