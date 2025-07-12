# config.py
# Configuration settings for the MNQ trading bot

# TODO: Fill in your API keys and connection details
SPOTGAMMA_API_KEY = "YOUR_SPOTGAMMA_API_KEY"
SPOTGAMMA_API_ENDPOINT_VOL = "YOUR_SPOTGAMMA_VOL_ENDPOINT"  # Example: "https://api.spotgamma.com/v1/volatility"
SPOTGAMMA_API_ENDPOINT_SURFACE = "YOUR_SPOTGAMMA_SURFACE_ENDPOINT"  # Example: "https://api.spotgamma.com/v1/surface"

BOOKMAP_API_KEY = "YOUR_BOOKMAP_API_KEY"  # Or connection details if not API based
BOOKMAP_CONNECTION_INFO = {
    "host": "localhost",
    "port": 7500,  # Example port
    "historical_bundle_path": "PATH_TO_YOUR_BOOKMAP_HISTORICAL_BUNDLE"  # For backtesting if applicable
}

# Trading parameters
TRADING_SYMBOL = "MNQ"
TIMEZONE = "America/New_York"  # Example: "America/New_York", "UTC"
TRADING_HOURS = {
    "start": "09:30",  # Example: "09:30"
    "end": "16:00"     # Example: "16:00"
}
OHLCV_PATH = ""  # Absolute path to 1-minute OHLCV data, will be requested at runtime or set via env var

# Strategy parameters
Z_SCORE_K = 2.0  # k_z for z-score trigger
Z_SCORE_N_BARS = 20  # n bars for delta standard deviation
ACCUMULATION_MIN_BARS = 5
ACCUMULATION_RANGE_PCT = 0.5  # range_pct for accumulation zone (e.g., 0.5 = 50% of ATR)
ACCUMULATION_DELTA_PCT = 0.5  # delta_pct for accumulation zone (e.g., 0.5 = 50% of mean_delta)
CONFIRMATION_WINDOW = 3  # bars for breakout/rollover confirmation
HIGHER_TF_EMA_PERIOD = 50  # 30-min 50-EMA period (calculated on 30-min bars)
RSI_PERIOD = 14
RSI_OVERBOUGHT = 80
RSI_OVERSOLD = 20

# Risk & Exit parameters
STOP_N_TICKS = 10  # Number of ticks for stop loss adjustment from last swing
ATR_PERIOD_STOP_TARGET = 14  # ATR period for stop and target calculation
DEFAULT_ATR_MULTIPLIER_TARGET = 1.0  # Default ATR multiplier for target if vol_rank is not available
VOL_RANK_LOOKBACK_DAYS = 5  # For intraday vol scaling of ATR multiplier

# Prop Firm Rules (example, adjust as needed)
# TODO: Fill in your specific prop firm rules
PROP_FIRM_MAX_DAILY_LOSS_PERCENT = 0.02  # e.g., 2% of account balance
PROP_FIRM_MAX_DRAWDOWN_PERCENT = 0.05  # e.g., 5% of account balance
PROP_FIRM_ACCOUNT_BALANCE = 100000  # Example account balance

# Execution mode: "paper" or "live"
EXECUTION_MODE = "paper"

# IBKR/Rithmic connection details (for live trading)
# TODO: Fill in if EXECUTION_MODE = "live"
IBKR_HOST = '127.0.0.1'
IBKR_PORT = 7497  # 7497 for TWS, 4001 for Gateway
IBKR_CLIENT_ID = 1
RITHMIC_USER = "YOUR_RITHMIC_USER"
RITHMIC_PASSWORD = "YOUR_RITHMIC_PASSWORD"
RITHMIC_SYSTEM_NAME = "YOUR_RITHMIC_SYSTEM_NAME"  # e.g., "RITHMIC PAPER TRADING"
RITHMIC_GATEWAY = "YOUR_RITHMIC_GATEWAY"  # e.g., "Chicago"

# Parameter grid for walk-forward optimization (example)
OPTIMIZATION_GRID = {
    "z_score_k": [1.5, 2.0, 2.5],
    "z_score_n_bars": [20, 30],
    "confirmation_window": [2, 3, 4],
    "atr_multiplier_target_min": [0.75, 1.0],
    "atr_multiplier_target_max": [1.25, 1.5, 1.75]
}

# Logging configuration
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FILE = "trading_bot.log"

# Backtesting specific
BACKTEST_START_DATE = "2023-01-01"  # Example
BACKTEST_END_DATE = "2023-03-31"  # Example
BACKTEST_INITIAL_CAPITAL = 100000
BACKTEST_COMMISSION_PER_CONTRACT = 0.50  # Example commission for MNQ
BACKTEST_SLIPPAGE_PER_CONTRACT = 0.25  # Example slippage in points (e.g., 1 tick for MNQ)
MIN_PRICE_INCREMENT = 0.25  # MNQ tick size

# Synthesized Delta parameters
SYNTH_DELTA_TRADE_SIZE_COL = 'volume'  # Column name for trade sizes in your OHLCV if it has buys/sells
SYNTH_DELTA_PRICE_COL = 'close'        # Price column to determine buy/sell direction based on price change
                                       # (if explicit buy/sell volume columns are not available)
SYNTH_DELTA_USE_PRICE_CHANGE_METHOD = True  # If True, uses price change to infer buy/sell for delta.
                                            # If False, assumes OHLCV has 'buy_volume' and 'sell_volume' columns.
