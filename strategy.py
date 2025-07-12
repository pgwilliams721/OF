# strategy.py
# Implements the trading strategy logic and indicator calculations.

import pandas as pd
import numpy as np
from typing import Optional, Dict, Any # Removed Tuple
import logging

# Local imports
try:
    import config
except ImportError:
    # Mock config for standalone testing or import from other locations
    class MockConfig:
        Z_SCORE_K = 2.0
        Z_SCORE_N_BARS = 20
        ACCUMULATION_MIN_BARS = 5
        ACCUMULATION_RANGE_PCT = 0.5
        ACCUMULATION_DELTA_PCT = 0.5
        CONFIRMATION_WINDOW = 3
        HIGHER_TF_EMA_PERIOD = 50
        RSI_PERIOD = 14
        RSI_OVERBOUGHT = 80
        RSI_OVERSOLD = 20
        ATR_PERIOD_STOP_TARGET = 14
        DEFAULT_ATR_MULTIPLIER_TARGET = 1.0
        VOL_RANK_LOOKBACK_DAYS = 5
        LOG_LEVEL = "INFO"
        TRADING_SYMBOL = "MNQ" # Added for potential use in strategy context
        MIN_PRICE_INCREMENT = 0.25 # Added for stop/target calculations

    config = MockConfig()

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

class TradingStrategy:
    """
    Implements the "Delta-Rollover Pullback" trading strategy.
    """

    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """
        Initializes the TradingStrategy with given parameters or defaults from config.

        Args:
            params (Optional[Dict[str, Any]]): Strategy parameters to override config defaults.
        """
        self.params = {
            "z_score_k": config.Z_SCORE_K,
            "z_score_n_bars": config.Z_SCORE_N_BARS,
            "accumulation_min_bars": config.ACCUMULATION_MIN_BARS,
            "accumulation_range_pct": config.ACCUMULATION_RANGE_PCT,
            "accumulation_delta_pct": config.ACCUMULATION_DELTA_PCT,
            "confirmation_window": config.CONFIRMATION_WINDOW,
            "higher_tf_ema_period": config.HIGHER_TF_EMA_PERIOD,
            "rsi_period": config.RSI_PERIOD,
            "rsi_overbought": config.RSI_OVERBOUGHT,
            "rsi_oversold": config.RSI_OVERSOLD,
            "atr_period": config.ATR_PERIOD_STOP_TARGET,
            "vol_rank_lookback_days": config.VOL_RANK_LOOKBACK_DAYS,
            "default_atr_multiplier_target": config.DEFAULT_ATR_MULTIPLIER_TARGET,
            "min_price_increment": config.MIN_PRICE_INCREMENT,
        }
        if params:
            self.params.update(params)
        logger.info(f"Strategy initialized with parameters: {self.params}")

    def _calculate_atr(self, high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
        """Calculates Average True Range (ATR)."""
        if period <= 0: return pd.Series(0.0, index=high.index)
        tr1 = pd.DataFrame(high - low)
        tr2 = pd.DataFrame(abs(high - close.shift(1)))
        tr3 = pd.DataFrame(abs(low - close.shift(1)))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
        return atr.fillna(0) # Fill initial NaNs

    def _calculate_ema(self, series: pd.Series, period: int) -> pd.Series:
        """Calculates Exponential Moving Average (EMA)."""
        if period <= 0: return series # Or pd.Series(np.nan, index=series.index)
        return series.ewm(span=period, adjust=False, min_periods=period).mean().fillna(method='bfill')


    def _calculate_rsi(self, close: pd.Series, period: int) -> pd.Series:
        """Calculates Relative Strength Index (RSI)."""
        if period <= 0: return pd.Series(50.0, index=close.index) # Neutral RSI
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
        loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.fillna(50) # Fill initial NaNs with neutral 50

    def _calculate_delta_zscore(self, delta: pd.Series, period: int) -> pd.Series:
        """Calculates the z-score of delta."""
        if period <= 0: return pd.Series(0.0, index=delta.index)
        mean_delta = delta.rolling(window=period, min_periods=max(1, period // 2)).mean()
        std_delta = delta.rolling(window=period, min_periods=max(1, period // 2)).std()
        z_score = (delta - mean_delta) / std_delta
        return z_score.fillna(0) # Fill NaNs, often at the start or where std is 0

    def _get_higher_tf_bias(self, data_1min: pd.DataFrame, ema_period: int) -> pd.Series:
        """Calculates higher timeframe (30-min) EMA slope for bias."""
        if 'close' not in data_1min.columns or ema_period <=0:
            return pd.Series(0, index=data_1min.index) # Neutral bias

        try:
            # Resample to 30-min timeframe
            # Ensure the index is a DatetimeIndex
            if not isinstance(data_1min.index, pd.DatetimeIndex):
                logger.error("Data index must be DatetimeIndex for resampling.")
                return pd.Series(0, index=data_1min.index)

            data_30min = data_1min['close'].resample('30min').last().to_frame()
            if data_30min.empty or len(data_30min) < ema_period:
                 logger.warning(f"Not enough 30-min bars for EMA({ema_period}). Defaulting to neutral bias.")
                 return pd.Series(0, index=data_1min.index) # Neutral bias

            data_30min['ema'] = self._calculate_ema(data_30min['close'], ema_period)
            data_30min['ema_slope'] = data_30min['ema'].diff()

            # Map 30-min slope back to 1-min timeframe
            bias = data_30min['ema_slope'].reindex(data_1min.index, method='ffill')

            # Convert slope to bias: 1 for up, -1 for down, 0 for flat/undefined
            bias_signal = pd.Series(0, index=data_1min.index)
            bias_signal[bias > 0] = 1
            bias_signal[bias < 0] = -1
            return bias_signal.fillna(0)
        except Exception as e:
            logger.error(f"Error calculating higher TF bias: {e}", exc_info=True)
            return pd.Series(0, index=data_1min.index) # Neutral bias on error

    def _calculate_vol_rank_atr_multiplier(self, atr_1min: pd.Series) -> pd.Series:
        """
        Calculates ATR multiplier based on intraday volatility rank.
        vol_rank = percentile of 5-day ATR (using daily ATRs)
        atr_mult = clip(vol_rank / 20, 0.75, 1.5)
        """
        if atr_1min.empty or not isinstance(atr_1min.index, pd.DatetimeIndex):
            logger.warning("ATR series is empty or index is not DatetimeIndex for vol rank.")
            return pd.Series(self.params["default_atr_multiplier_target"], index=atr_1min.index)

        try:
            # Calculate daily ATR from 1-min ATR (e.g., by taking the last ATR of the day or average)
            # For simplicity, let's assume 1-min ATR is representative enough for daily ranking,
            # or use daily OHLC if available. Here we resample the 1-min ATR.
            daily_atr_approx = atr_1min.resample('D').last() # Could also be .mean() or .max()
            if daily_atr_approx.empty or len(daily_atr_approx) < self.params["vol_rank_lookback_days"]:
                logger.warning("Not enough daily data for volatility ranking. Using default ATR multiplier.")
                return pd.Series(self.params["default_atr_multiplier_target"], index=atr_1min.index)

            # Calculate rolling percentile rank of daily ATR over `vol_rank_lookback_days`
            # rank_pct returns values between 0 and 1. We need 0 to 100 for "percentile".
            vol_rank_daily = daily_atr_approx.rolling(window=self.params["vol_rank_lookback_days"], min_periods=1)\
                                            .apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=True)

            # Map daily vol_rank back to 1-min timeframe
            vol_rank_1min = vol_rank_daily.reindex(atr_1min.index, method='ffill').fillna(50) # Fill NaNs with median rank

            atr_mult = (vol_rank_1min / 20.0).clip(lower=0.75, upper=1.5)
            return atr_mult.fillna(self.params["default_atr_multiplier_target"])
        except Exception as e:
            logger.error(f"Error calculating vol rank ATR multiplier: {e}", exc_info=True)
            return pd.Series(self.params["default_atr_multiplier_target"], index=atr_1min.index)

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Generates trading signals based on the strategy rules.

        Args:
            data (pd.DataFrame): Input DataFrame with 'open', 'high', 'low', 'close', 'volume', 'delta'.
                                 Index must be DatetimeIndex.

        Returns:
            pd.DataFrame: DataFrame with signals ('signal', 'entry_price', 'stop_loss', 'take_profit').
                          'signal': 1 for long, -1 for short, 0 for no signal.
        """
        if not all(col in data.columns for col in ['open', 'high', 'low', 'close', 'delta']):
            logger.error("Data missing required columns for signal generation.")
            return pd.DataFrame(index=data.index) # Return empty DF or with error column

        df = data.copy()

        # 1. Calculate Indicators
        df['atr'] = self._calculate_atr(df['high'], df['low'], df['close'], self.params["atr_period"])
        df['rsi'] = self._calculate_rsi(df['close'], self.params["rsi_period"])
        df['delta_zscore'] = self._calculate_delta_zscore(df['delta'], self.params["z_score_n_bars"])
        df['higher_tf_bias'] = self._get_higher_tf_bias(df, self.params["higher_tf_ema_period"])
        df['atr_multiplier'] = self._calculate_vol_rank_atr_multiplier(df['atr']) # Calculate once for the series

        # Calculate mean delta for accumulation zone check
        mean_delta_period = self.params["z_score_n_bars"] # Use same period as z-score for consistency
        df['mean_delta'] = df['delta'].rolling(window=mean_delta_period, min_periods=max(1, mean_delta_period // 2)).mean().fillna(0)

        # Initialize signal columns
        df['signal'] = 0
        df['entry_price'] = np.nan
        df['stop_loss'] = np.nan
        df['take_profit'] = np.nan
        df['debug_reason'] = "" # For tracking why a signal was generated or not

        # 2. Strategy Logic
        # Iterate through data to apply path-dependent logic (like confirmation window)
        # For vectorbt, this loop would be replaced by vectorized operations or custom processors.
        # This is a more explicit, row-by-row simulation for clarity of logic.
        for i in range(max(self.params["z_score_n_bars"], self.params["confirmation_window"]), len(df)):
            current_bar = df.iloc[i]
            prev_bar = df.iloc[i-1]

            # --- RSI Filter ---
            if (current_bar['rsi'] > self.params["rsi_overbought"] and current_bar['higher_tf_bias'] >= 0) or \
               (current_bar['rsi'] < self.params["rsi_oversold"] and current_bar['higher_tf_bias'] <= 0):
                df.loc[df.index[i], 'debug_reason'] = "RSI over-extension filter"
                continue # Skip if RSI is over-extended against potential trade

            # --- Aggressive Buying/Selling (Z-score trigger) ---
            is_aggressive_buy = current_bar['delta_zscore'] >= self.params["z_score_k"]
            is_aggressive_sell = current_bar['delta_zscore'] <= -self.params["z_score_k"]

            # --- Accumulation Zone ---
            # Check last `min_bars` for accumulation conditions
            accumulation_check_window = df.iloc[max(0, i - self.params["accumulation_min_bars"] + 1) : i+1]
            is_in_accumulation_long_potential = False
            is_in_accumulation_short_potential = False

            if len(accumulation_check_window) >= self.params["accumulation_min_bars"]:
                range_cond = (accumulation_check_window['high'] - accumulation_check_window['low']) < (self.params["accumulation_range_pct"] * accumulation_check_window['atr'])
                # Ensure mean_delta is not zero to avoid issues with delta_cond if delta is also zero
                # Using a small epsilon for comparison if mean_delta is very close to zero.
                mean_delta_abs = abs(accumulation_check_window['mean_delta'])
                delta_cond = abs(accumulation_check_window['delta']) < (self.params["accumulation_delta_pct"] * mean_delta_abs.replace(0, np.nan).fillna(method='ffill').fillna(method='bfill').fillna(1e-6))

                # Accumulation for a long: low delta (not strong selling), tight range
                if (range_cond & delta_cond).all():  # All bars in window must satisfy
                    is_in_accumulation_long_potential = True # General accumulation, direction decided later
                    is_in_accumulation_short_potential = True


            # --- Breakout -> Rollover Confirmation ---
            # This needs to check a window of bars.
            # Example: Price breaks out, delta follows (or vice-versa) within `confirmation_window`

            # For Long Signal:
            # 1. Aggressive buying OR in accumulation zone (ready for markup)
            # 2. Higher TF bias is long (or neutral, if configured)
            # 3. Rollover confirmation (price leads or delta leads)
            if (is_aggressive_buy or is_in_accumulation_long_potential) and current_bar['higher_tf_bias'] >= 0:  # Allow neutral bias
                # Confirmation logic (simplified example):
                # Price makes a new high in window OR delta flips positive strongly after price
                # This is complex to vectorize simply, often needs state or careful windowing.
                # Let's simulate a "price lead, delta confirm" or "delta lead, price confirm"

                # Simplified: if aggressive buy, check if price also moved up recently
                # If accumulation, check if price broke recent range high
                # This part is crucial and needs careful definition for "rollover"

                # Placeholder for "Rollover Confirmation"
                # Price-leads: Price breaks recent high, delta turns positive within X bars
                # Delta-leads: Delta spikes positive, price follows with a breakout within X bars
                # For now, let's assume the z-score trigger itself is a strong part of this.
                # A more robust "rollover" would look for a change in control.

                # Simplified entry: If aggressive buy signal and bias aligns, and not overbought
                if is_aggressive_buy :
                    df.loc[df.index[i], 'signal'] = 1
                    df.loc[df.index[i], 'entry_price'] = current_bar['close'] # Enter at close of signal bar
                    df.loc[df.index[i], 'debug_reason'] = "Aggressive Buy + Bias"
                elif is_in_accumulation_long_potential and prev_bar['delta_zscore'] < self.params["z_score_k"] and current_bar['delta_zscore'] >= self.params["z_score_k"]:
                    # Exiting accumulation with a delta surge
                    df.loc[df.index[i], 'signal'] = 1
                    df.loc[df.index[i], 'entry_price'] = current_bar['close']
                    df.loc[df.index[i], 'debug_reason'] = "Accumulation Breakout (Long) + Bias"


            # For Short Signal:
            # 1. Aggressive selling OR in accumulation zone (ready for markdown)
            # 2. Higher TF bias is short (or neutral)
            # 3. Rollover confirmation
            elif (is_aggressive_sell or is_in_accumulation_short_potential) and current_bar['higher_tf_bias'] <= 0:  # Allow neutral bias
                if is_aggressive_sell:
                    df.loc[df.index[i], 'signal'] = -1
                    df.loc[df.index[i], 'entry_price'] = current_bar['close']
                    df.loc[df.index[i], 'debug_reason'] = "Aggressive Sell + Bias"
                elif is_in_accumulation_short_potential and prev_bar['delta_zscore'] > -self.params["z_score_k"] and current_bar['delta_zscore'] <= -self.params["z_score_k"]:
                     # Exiting accumulation with a delta plunge
                    df.loc[df.index[i], 'signal'] = -1
                    df.loc[df.index[i], 'entry_price'] = current_bar['close']
                    df.loc[df.index[i], 'debug_reason'] = "Accumulation Breakout (Short) + Bias"

            # --- Stop Loss and Take Profit Calculation (only if signal generated) ---
            if df.loc[df.index[i], 'signal'] != 0:
                atr_at_signal = current_bar['atr']
                min_tick = self.params["min_price_increment"]

                # Stop Loss: max(last_swing ± n_ticks, 0.5 * ATR(14))
                # Last swing: for simplicity, use recent low/high over a short window (e.g., 10 bars)
                # This is a simplified swing point. Proper swing detection is more involved.
                lookback_swing = 10
                recent_window = df.iloc[max(0, i - lookback_swing + 1) : i+1]

                if df.loc[df.index[i], 'signal'] == 1: # Long
                    last_swing_low = recent_window['low'].min()
                    stop_atr_component = current_bar['close'] - (0.5 * atr_at_signal) # Alternative based on entry
                    stop_swing_component = last_swing_low - (config.STOP_N_TICKS * min_tick)
                    df.loc[df.index[i], 'stop_loss'] = min(stop_atr_component, stop_swing_component) # Tighter of two
                    # Ensure stop is rounded to tick size
                    df.loc[df.index[i], 'stop_loss'] = np.floor(df.loc[df.index[i], 'stop_loss'] / min_tick) * min_tick


                elif df.loc[df.index[i], 'signal'] == -1: # Short
                    last_swing_high = recent_window['high'].max()
                    stop_atr_component = current_bar['close'] + (0.5 * atr_at_signal)
                    stop_swing_component = last_swing_high + (config.STOP_N_TICKS * min_tick)
                    df.loc[df.index[i], 'stop_loss'] = max(stop_atr_component, stop_swing_component) # Tighter of two
                    df.loc[df.index[i], 'stop_loss'] = np.ceil(df.loc[df.index[i], 'stop_loss'] / min_tick) * min_tick


                # Dynamic Take Profit: atr_mult * ATR(14)
                # atr_mult auto-scales to intraday vol: clip(vol_rank / 20, 0.75, 1.5)
                df['atr_multiplier'] = self._calculate_vol_rank_atr_multiplier(df['atr']) # Calculate once for the series
                current_atr_mult = df.loc[df.index[i], 'atr_multiplier']

                if df.loc[df.index[i], 'signal'] == 1: # Long
                    tp_distance = current_atr_mult * atr_at_signal
                    df.loc[df.index[i], 'take_profit'] = current_bar['close'] + tp_distance
                    df.loc[df.index[i], 'take_profit'] = np.ceil(df.loc[df.index[i], 'take_profit'] / min_tick) * min_tick

                elif df.loc[df.index[i], 'signal'] == -1: # Short
                    tp_distance = current_atr_mult * atr_at_signal
                    df.loc[df.index[i], 'take_profit'] = current_bar['close'] - tp_distance
                    df.loc[df.index[i], 'take_profit'] = np.floor(df.loc[df.index[i], 'take_profit'] / min_tick) * min_tick

        # Shift signals to enter on next bar's open for backtesting frameworks like vectorbt
        # However, the current logic implies entry at 'close' of signal bar.
        # For vectorbt, signals should be True/False for entry/exit points.
        # This function's output is more informational for now.
        # vectorbt would typically take 'entries' and 'exits' boolean Series.

        # Let's create entry and exit columns that vectorbt might use
        # This is a simplified mapping from the row-by-row logic.
        # A full vectorbt integration would define `entries` and `exits` more directly.
        df['entry_long'] = (df['signal'] == 1)
        df['entry_short'] = (df['signal'] == -1)

        # Exits are not generated here, they would be handled by vectorbt's SL/TP mechanisms
        # or by separate exit signals.

        logger.info("Signal generation complete.")
        return df[['open', 'high', 'low', 'close', 'volume', 'delta', 'atr', 'rsi', 'delta_zscore', 'higher_tf_bias',
                   'signal', 'entry_price', 'stop_loss', 'take_profit', 'debug_reason', 'entry_long', 'entry_short', 'atr_multiplier']]


if __name__ == '__main__':
    # Example Usage (for testing this module)
    # Create dummy data matching expected input
    idx = pd.to_datetime([f'2023-01-01 {h:02d}:{m:02d}:00' for h in range(9, 11) for m in range(60)])
    n = len(idx)
    data = pd.DataFrame({
        'open': np.random.uniform(15000, 15100, n),
        'high': np.random.uniform(15000, 15100, n),
        'low': np.random.uniform(15000, 15100, n),
        'close': np.random.uniform(15000, 15100, n),
        'volume': np.random.randint(10, 100, n),
        'delta': np.random.randint(-50, 50, n)
    }, index=idx)
    data['high'] = data[['open', 'close']].max(axis=1) + np.random.uniform(0, 5, n)
    data['low'] = data[['open', 'close']].min(axis=1) - np.random.uniform(0, 5, n)

    # Ensure OHLC consistency
    temp_max = data[['open', 'close']].max(axis=1)
    temp_min = data[['open', 'close']].min(axis=1)
    data['high'] = data['high'].combine(temp_max, max)
    data['low'] = data['low'].combine(temp_min, min)


    strategy = TradingStrategy()

    # Test indicator calculations (can be done by inspecting the output df)
    logger.info("Calculating indicators as part of generate_signals...")

    # Test signal generation
    signals_df = strategy.generate_signals(data.copy()) # Use a copy

    print("\nSignals DataFrame Head:")
    print(signals_df.head())

    print("\nSignals DataFrame Tail:")
    print(signals_df.tail())

    print("\nSignal Counts:")
    print(signals_df['signal'].value_counts())

    # Check some specific calculated columns
    if not signals_df.empty:
        print("\nSample ATR values:")
        print(signals_df['atr'].dropna().head())
        print("\nSample RSI values:")
        print(signals_df['rsi'].dropna().head())
        print("\nSample Delta Z-Score values:")
        print(signals_df['delta_zscore'].dropna().head())
        print("\nSample Higher TF Bias values:")
        print(signals_df['higher_tf_bias'].value_counts())

        # Print rows where signals are generated
        generated_signals = signals_df[signals_df['signal'] != 0]
        if not generated_signals.empty:
            print("\nGenerated Signals:")
            print(generated_signals[['close', 'delta_zscore', 'higher_tf_bias', 'rsi', 'signal', 'entry_price', 'stop_loss', 'take_profit', 'debug_reason', 'atr_multiplier']])
        else:
            print("\nNo signals generated in this sample run.")

    logger.info("strategy.py module tests finished.")
