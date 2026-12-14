"""Chronological, held-out educational signal experiment.

Signals formed at close t predict the t -> t+1 close-to-close return. Execution
at that close is an idealization, not a production execution model. Costs are
charged per unit of position turnover, including entry and final liquidation.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score
from sklearn.tree import DecisionTreeClassifier

FEATURES = ['Return_Lag1', 'Return_Lag3', 'Return_Lag5', 'MA10', 'MA20']


def make_signal_data(close, lower=-0.001, upper=0.001):
    if not lower < upper:
        raise ValueError('lower must be smaller than upper')
    close = close.sort_index()
    if not close.index.is_unique:
        raise ValueError('Price timestamps must be unique')
    data = pd.DataFrame({'Close': close})
    data['Return'] = data['Close'].pct_change(fill_method=None)
    for lag in [1, 3, 5, 10]:
        data[f'Return_Lag{lag}'] = data['Return'].shift(lag)
    for window in [10, 20]:
        data[f'MA{window}'] = data['Close'].rolling(window).mean()
    data['Next_Return'] = data['Return'].shift(-1)
    # Drop the unknown final outcome BEFORE defining labels.
    data = data.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURES + ['Next_Return'])
    data['Signal'] = np.select(
        [data['Next_Return'] > upper, data['Next_Return'] < lower], [1, -1], default=0)
    return data


def backtest_signals(close, lower=-0.001, upper=0.001, test_size=0.2, fee_bps=10):
    if not 0 < test_size < 1 or fee_bps < 0:
        raise ValueError('Require 0 < test_size < 1 and nonnegative fee_bps')
    data = make_signal_data(close, lower, upper)
    split = int(len(data) * (1 - test_size))
    # Purge one boundary observation: its label uses the first test price.
    train, test = data.iloc[:split - 1], data.iloc[split:].copy()
    if len(train) < 2 or test.empty:
        raise ValueError('Not enough observations after lagging and chronological split')
    model = DecisionTreeClassifier(max_depth=3, random_state=42)
    model.fit(train[FEATURES], train['Signal'])
    test['Predicted_Signal'] = model.predict(test[FEATURES])
    test['Gross_Strategy_Return'] = test['Predicted_Signal'] * test['Next_Return']
    turnover = test['Predicted_Signal'].diff().abs()
    turnover.iloc[0] = abs(test['Predicted_Signal'].iloc[0])
    turnover.iloc[-1] += abs(test['Predicted_Signal'].iloc[-1])
    test['Turnover'] = turnover
    test['Strategy_Return'] = test['Gross_Strategy_Return'] - turnover * fee_bps / 10000
    test['Strategy_Wealth'] = (1 + test['Strategy_Return']).cumprod()
    test['Market_Wealth'] = (1 + test['Next_Return']).cumprod()
    return model, test, accuracy_score(test['Signal'], test['Predicted_Signal'])
