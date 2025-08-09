"""
A simple, vectorized backtesting script for trading strategies.

How to Use:
1.  Prepare your data:
    - Your 1-minute NQ data should be in a CSV file.
    - The CSV must contain at least the following columns: 'timestamp', 'open', 'high', 'low', 'close'.
    - The 'timestamp' column should be in a format that pandas can recognize (e.g., 'YYYY-MM-DD HH:MM:SS').

2.  Set the parameters:
    - In the "User-Defined Parameters" section below, change the `DATA_FILE` variable to the path of your CSV file.
    - Adjust the strategy parameters (e.g., `SHORT_WINDOW`, `LONG_WINDOW`) as needed.

3.  Define your strategy:
    - The script includes a `sample_strategy` based on a moving average crossover.
    - To implement your own rules, create a new function that follows the same structure.
    - Your function must take a pandas DataFrame as input and return a DataFrame with a 'signal' column.
    - The 'signal' column should contain:
        -  1: when you want to be in a long position.
        - -1: when you want to be in a short position.
        -  0: when you want to be flat (no position).
    - See the `sample_strategy` function for a detailed example.

4.  Run the script:
    - Make sure you have pandas and numpy installed (`pip install pandas numpy`).
    - Execute the script from your terminal: `python backtester.py`
    - The script will load the data, apply the strategy, run the backtest, and print the performance metrics.
"""
import pandas as pd
import numpy as np

# --- 1. User-Defined Parameters ---
# You can change these parameters to fit your needs.

# Path to your data file. Make sure it's in the same directory or provide the full path.
DATA_FILE = "nq_data.csv"

# Parameters for the sample strategy.
# These will be passed to your strategy function.
SHORT_WINDOW = 20
LONG_WINDOW = 50

# --- 2. Data Loading ---
def load_data(filepath):
    """
    Loads data from a CSV file into a pandas DataFrame.

    Args:
        filepath (str): The path to the CSV file.

    Returns:
        pd.DataFrame: A DataFrame with the loaded data, or None if the file is not found.
    """
    try:
        df = pd.read_csv(filepath)
        # It's important to have a datetime index for time-series analysis
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df.set_index('timestamp', inplace=True)
        print("Data loaded successfully.")
        return df
    except FileNotFoundError:
        print(f"Error: The file '{filepath}' was not found.")
        print("Please make sure the data file is in the same directory as the script,")
        print("or provide the correct path in the DATA_FILE variable.")
        return None

# --- 3. Trading Strategy ---
# This is a sample strategy. You can replace this with your own logic.
def sample_strategy(df, short_window, long_window):
    """
    Generates a trading signal based on a moving average crossover.

    *** HOW TO IMPLEMENT YOUR OWN STRATEGY ***
    1.  Create a new function with a unique name (e.g., `my_awesome_strategy`).
    2.  The function must accept a DataFrame `df` as its first argument.
        You can also accept additional parameters (like `short_window`).
    3.  Your function must return a DataFrame that includes a 'signal' column.
        - The 'signal' column should be 1 for a long position, -1 for a short, and 0 for flat.
    4.  In the `if __name__ == "__main__"` block at the bottom of the script,
        change `sample_strategy` to the name of your new function.

    Args:
        df (pd.DataFrame): The input data.
        short_window (int): The lookback period for the short moving average.
        long_window (int): The lookback period for the long moving average.

    Returns:
        pd.DataFrame: The data with an added 'signal' column.
    """
    print(f"Applying the sample strategy (SMA {short_window}/{long_window} crossover)...")

    data = df.copy()

    # Calculate moving averages
    data['short_mavg'] = data['close'].rolling(window=short_window, min_periods=1).mean()
    data['long_mavg'] = data['close'].rolling(window=long_window, min_periods=1).mean()

    # Generate the signal based on the crossover
    # 1 indicates a long position (short MA > long MA)
    # -1 indicates a short position (short MA < long MA)
    data['signal'] = 0
    data.loc[data['short_mavg'] > data['long_mavg'], 'signal'] = 1
    data.loc[data['short_mavg'] < data['long_mavg'], 'signal'] = -1

    print("Strategy applied successfully.")
    return data

# --- 4. Backtesting Engine ---
def run_backtest(data_with_signals, initial_capital=100000.0):
    """
    Runs a vectorized backtest on the data with signals.

    Args:
        data_with_signals (pd.DataFrame): The data with the 'signal' column.
        initial_capital (float): The starting capital for the backtest.

    Returns:
        pd.DataFrame: A DataFrame containing the portfolio performance over time.
    """
    print("\nRunning the backtest...")

    portfolio = pd.DataFrame(index=data_with_signals.index)

    # Calculate the percentage change in price, which represents market returns
    portfolio['market_returns'] = data_with_signals['close'].pct_change()

    # The strategy returns are the market returns multiplied by the signal from the previous day.
    # We shift the signal by 1 to ensure we trade on the next bar, avoiding lookahead bias.
    portfolio['strategy_returns'] = portfolio['market_returns'] * data_with_signals['signal'].shift(1)

    # Calculate cumulative returns for both buy-and-hold and the strategy
    # We start with an initial capital and compound the returns over time.
    portfolio['buy_and_hold'] = (1 + portfolio['market_returns']).cumprod() * initial_capital
    portfolio['strategy_equity'] = (1 + portfolio['strategy_returns']).cumprod() * initial_capital

    # Handle cases where equity is not calculated (e.g., first row) by filling forward
    portfolio.ffill(inplace=True)
    # Fill any remaining NaNs at the start with the initial capital
    portfolio.fillna(initial_capital, inplace=True)

    print("Backtest completed.")
    return portfolio

# --- 5. Performance Metrics ---
def calculate_and_display_performance(portfolio, risk_free_rate=0.02):
    """
    Calculates and displays key performance metrics.

    Args:
        portfolio (pd.DataFrame): The portfolio DataFrame from the backtest.
        risk_free_rate (float): The annual risk-free rate for Sharpe ratio.
    """
    print("\n--- Performance Metrics ---")

    # --- Strategy Performance ---
    print("\n[Strategy]")
    initial_value = portfolio['strategy_equity'].iloc[0]
    final_value = portfolio['strategy_equity'].iloc[-1]

    total_return = (final_value / initial_value) - 1
    print(f"Total Return: {total_return:.2%}")

    # Time-based calculations
    total_days = (portfolio.index[-1] - portfolio.index[0]).days
    if total_days > 0:
        # Use 252 for trading days in a year for annualized calculations
        annualized_return = (1 + total_return) ** (252 / total_days) - 1
        print(f"Annualized Return: {annualized_return:.2%}")

        annualized_volatility = portfolio['strategy_returns'].std() * np.sqrt(252)
        print(f"Annualized Volatility: {annualized_volatility:.2%}")

        sharpe_ratio = (annualized_return - risk_free_rate) / annualized_volatility
        print(f"Sharpe Ratio: {sharpe_ratio:.2f}")

    # --- Buy and Hold Performance ---
    print("\n[Buy and Hold]")
    bh_initial = portfolio['buy_and_hold'].iloc[0]
    bh_final = portfolio['buy_and_hold'].iloc[-1]

    bh_total_return = (bh_final / bh_initial) - 1
    print(f"Total Return: {bh_total_return:.2%}")

    if total_days > 0:
        bh_annualized_return = (1 + bh_total_return) ** (252 / total_days) - 1
        print(f"Annualized Return: {bh_annualized_return:.2%}")

    print("-" * 29)
    print(f"Final Strategy Equity: ${final_value:,.2f}")
    print(f"Final Buy & Hold Equity: ${bh_final:,.2f}")
    print("-" * 29)

# --- Main Execution ---
if __name__ == "__main__":
    # Load the data
    data = load_data(DATA_FILE)

    if data is not None:
        print("\n--- Backtest Starting ---")

        # Apply the trading strategy
        # To use your own strategy, change the function name below
        data_with_signals = sample_strategy(data, SHORT_WINDOW, LONG_WINDOW)

        # Display the data with signals for verification
        print("\n--- Data with Signals (last 10 rows) ---")
        print(data_with_signals.tail(10))

        # Run the backtest
        portfolio = run_backtest(data_with_signals)

        # Calculate and display performance metrics
        calculate_and_display_performance(portfolio)

        print("\n--- Backtest Finished ---")
