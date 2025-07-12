# MNQ Delta-Rollover Pullback Trading Bot

This project implements a Python trading bot for Micro-Nasdaq (MNQ) futures based on an enhanced "Delta-Rollover Pullback" strategy. It includes modules for data handling, strategy logic, execution (paper and live placeholders), and a `vectorbt` based backtesting notebook.

## Features

*   **Strategy:** Implements the "Delta-Rollover Pullback" strategy with the following components:
    *   **Aggressive Buying/Selling:** Z-score of delta (`k_z * σ_delta(n bars)`).
    *   **Accumulation Zone:** Low volatility range and low delta magnitude.
    *   **Breakout & Rollover Confirmation:** Simplified confirmation based on z-score triggers post-accumulation or aggressive delta.
    *   **Higher Timeframe Bias:** 30-minute 50-EMA slope.
    *   **RSI Filter:** Over-extension filter (RSI > 80 for longs, < 20 for shorts).
*   **Risk Management:**
    *   Stop Loss: `max(last_swing ± n_ticks, 0.5 * ATR(14))`.
    *   Dynamic Take Profit: `atr_mult * ATR(14)`, where `atr_mult` scales with intraday volatility rank `clip(vol_rank / 20, 0.75, 1.5)`.
    *   Pre-trade risk check against daily prop firm loss limits.
*   **Data Handling:**
    *   Loads 1-minute OHLCV data from CSV.
    *   Synthesizes delta from OHLCV if tick delta is unavailable.
    *   Placeholders for real-time SpotGamma (volatility/surface data) and Bookmap (order flow) feeds.
*   **Backtesting:**
    *   Uses `vectorbt` for portfolio-level backtesting.
    *   `backtest.ipynb` provides a Colab-friendly environment to run simulations.
    *   Outputs key performance metrics: CAGR, Sharpe Ratio, Win Rate %, Max Drawdown.
*   **Modularity:** Code is organized into logical modules:
    *   `config.py`: Centralized configuration.
    *   `data_feeds.py`: Data loading and feed management.
    *   `strategy.py`: Indicator calculation and strategy logic.
    *   `execution.py`: Order execution (paper/live) and risk gatekeeping.
    *   `backtest.ipynb`: Jupyter notebook for backtesting.

## Project Structure

```
.
├── config.py               # Configuration settings
├── data_feeds.py           # Data loading, processing, and feed handlers
├── strategy.py             # Trading strategy logic and signal generation
├── execution.py            # Order execution (paper/live) and risk management
├── backtest.ipynb          # Jupyter notebook for backtesting with vectorbt
├── requirements.txt        # Python dependencies (will be created)
└── README.md               # This file
```

## Quick-Start Guide (Step-by-Step)

This guide helps you set up and run the backtester, primarily designed for use in Google Colab or a local Jupyter environment.

1.  **Clone/Upload to Colab (or Local Environment):**
    *   **Colab:**
        *   Upload the entire project folder (or individual files: `config.py`, `data_feeds.py`, `strategy.py`, `execution.py`, `backtest.ipynb`, `requirements.txt` once created) to your Google Drive.
        *   Open `backtest.ipynb` from Google Drive using Colab.
    *   **Local:**
        *   Clone the repository: `git clone <repository_url>`
        *   Navigate to the project directory: `cd <project_directory>`

2.  **Install Dependencies:**
    *   Open `backtest.ipynb`.
    *   Run the first code cell to install required Python packages:
        ```python
        %pip install vectorbt pandas numpy python-dotenv pyarrow
        ```
    *   Alternatively, if running locally and not using the notebook's pip command, create a virtual environment and install from `requirements.txt` (this file will be created in a subsequent step):
        ```bash
        python -m venv venv
        source venv/bin/activate  # On Windows: venv\Scripts\activate
        pip install -r requirements.txt
        ```

3.  **Configure API Keys (Optional for Backtesting):**
    *   Edit `config.py`.
    *   Fill in your SpotGamma and Bookmap API keys/connection details if you plan to extend to live data:
        ```python
        SPOTGAMMA_API_KEY = "YOUR_SPOTGAMMA_API_KEY"
        # ... other SpotGamma endpoints ...
        BOOKMAP_API_KEY = "YOUR_BOOKMAP_API_KEY"
        # ... other Bookmap details ...
        ```
    *   **Note:** For the initial backtest using historical CSV data, these keys are not strictly necessary but are good to set up for future use.

4.  **Set `OHLCV_PATH` Environment Variable (Crucial for Backtesting):**
    *   You need a CSV file with 1-minute OHLCV data. The expected columns are `timestamp,open,high,low,close,volume`. If your timestamp column has a different name, the `data_feeds.py` module will attempt to find it.
    *   **Colab:**
        *   Upload your OHLCV CSV file to your Colab session (e.g., by dragging it into the file explorer pane on the left) or to your Google Drive.
        *   In `backtest.ipynb`, before running the data loading cells, set the `OHLCV_PATH` environment variable. You can do this in a code cell:
            ```python
            import os
            os.environ['OHLCV_PATH'] = '/content/your_mnq_1min_data.csv' # if uploaded to session
            # os.environ['OHLCV_PATH'] = '/drive/MyDrive/path/to/your_mnq_1min_data.csv' # if in Google Drive
            ```
    *   **Local:**
        *   You can set this environment variable in your system, or create a `.env` file in the project root with the line:
            ```
            OHLCV_PATH=/path/to/your/local/mnq_1min_data.csv
            ```
        *   The notebook also attempts to load this from `.env` files.

5.  **Review and Customize `config.py` (Optional):**
    *   Open `config.py` and review other parameters such as:
        *   `BACKTEST_START_DATE`, `BACKTEST_END_DATE` (default is a 3-month period: 2023-01-01 to 2023-03-31).
        *   Strategy parameters (`Z_SCORE_K`, `ACCUMULATION_MIN_BARS`, etc.)
        *   Risk parameters (`PROP_FIRM_MAX_DAILY_LOSS_PERCENT`, etc.)
        *   Commissions and slippage for backtesting.

6.  **Run `backtest.ipynb`:**
    *   Execute all cells in the `backtest.ipynb` notebook from top to bottom.
    *   The notebook will:
        *   Load and prepare your data for the configured 3-month period.
        *   Generate trading signals based on the strategy.
        *   Run the `vectorbt` portfolio simulation.
        *   Print performance statistics (CAGR, Sharpe, Win Rate %, MaxDD).
        *   Display performance plots.
    *   Review the output metrics and plots to understand the strategy's historical performance.

7.  **Switch to Live Mode (Conceptual - For Future Development):**
    *   To prepare for live trading (this requires significant additional implementation in `execution.py` and data feeds):
        *   Modify `config.py`:
            ```python
            EXECUTION_MODE = "live"
            ```
        *   Fill in your actual broker API credentials (IBKR, Rithmic) in `config.py`.
        *   Fully implement the live data connections in `data_feeds.py` and live order execution in `execution.py`.
    *   **Caution:** Live trading carries significant risk. Ensure thorough testing in paper mode and a robust production environment before deploying live. Running live trading bots directly from a Jupyter Notebook is generally not recommended for production systems.

## Enhancement Ideas

This section outlines potential areas for future development and improvement of the trading bot:

*   **Volatility Filter on Z-Score:** Only take z-score signals if overall market volatility (e.g., VIX, ATR percentage) is within a certain regime (not too low, not too high to avoid whipsaws or extreme risk).
*   **Adaptive Sizing per Liquidity:** Adjust trade size based on real-time Bookmap depth or SpotGamma liquidity levels. Larger size in more liquid conditions, smaller in thin markets.
*   **Dynamic `k_z` for Z-Score:** Adjust the `k_z` threshold for the delta z-score trigger based on recent delta distribution characteristics (e.g., skewness, kurtosis) or detected market regime.
*   **Machine Learning for Signal Confirmation:** Use a simple ML model (e.g., Logistic Regression, Random Forest, or a small neural network) trained on historical data (features: indicators, delta patterns, price action) to provide a probability score for primary strategy signals, acting as a confirmation filter.
*   **Advanced Rollover Confirmation Logic:** Implement a more sophisticated definition of "rollover confirmation" beyond simple z-score triggers. This could involve:
    *   Detecting significant order flow imbalances (e.g., large trades at bid/ask, absorption patterns) from Bookmap data within the `confirmation_window`.
    *   Looking for specific sequences of price action and delta changes (e.g., price breaks a key level, delta follows with sustained pressure).
*   **Time-of-Day Filter/Regime:** Restrict trading to specific hours known for better strategy performance (e.g., avoid pre-market chop or lunch lulls if historical analysis shows they perform poorly).
*   **Parameter Optimization Engine:** Integrate a systematic walk-forward optimization framework for key strategy parameters (e.g., `Z_SCORE_K`, `Z_SCORE_N_BARS`, ATR periods) using `vectorbt.Optimizer` or similar tools.
*   **Market Regime Detection:** Implement logic to classify the current market regime (e.g., trending, mean-reverting, high/low volatility, choppy) and adapt strategy parameters or even switch strategy variations accordingly.
*   **Correlation Filter with Other Indices:** Monitor correlation with related instruments (e.g., ES, RTY). Avoid trades or reduce size if MNQ is strongly diverging from correlated markets beyond a certain threshold, potentially indicating an anomaly or outlier move.
*   **News Event Avoidance:** Integrate an economic news calendar API (e.g., from ForexFactory, Investing.com) to automatically pause trading or widen stops/targets around major, market-moving news releases.
*   **Improved Stop-Loss Mechanisms:** Explore more dynamic stop-loss types, such as chandelier stops, volatility-adjusted trailing stops, or time-based stops.
*   **Partial Take Profits:** Implement logic to scale out of positions at multiple take-profit levels.
*   **Detailed Order Flow Feature Engineering:** If using Bookmap live, extract more granular features from order flow data (e.g., HVN shifts, LULD resets, aggressive buyer/seller ratios) to enhance signal generation or filtering.

---

**Disclaimer:** Trading financial markets involves substantial risk of loss and is not suitable for every investor. The information and code provided in this project are for educational and research purposes only and should not be construed as financial advice or a recommendation to trade.
