# data_feeds.py
# Handles data loading, real-time feeds, and delta synthesis.

import pandas as pd
import numpy as np
from typing import Optional, Dict, Any
import logging
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Local imports
try:
    import config
except ImportError:
    # This is to allow an external script to import this module
    # without having config.py in the same directory,
    # assuming config values are set elsewhere or via environment variables.
    class MockConfig:
        SPOTGAMMA_API_KEY = os.getenv("SPOTGAMMA_API_KEY")
        # ... add other config variables if needed by this module directly
        SYNTH_DELTA_TRADE_SIZE_COL = 'volume'
        SYNTH_DELTA_PRICE_COL = 'close'
        SYNTH_DELTA_USE_PRICE_CHANGE_METHOD = True
        OHLCV_PATH = os.getenv("OHLCV_PATH")
        LOG_LEVEL = "INFO"

    config = MockConfig()


logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

class DataFeeds:
    """
    Manages historical data loading, real-time data connections (placeholder),
    and delta synthesis.
    """

    def __init__(self) -> None:
        """Initializes the DataFeeds class."""
        self.spotgamma_api_key: Optional[str] = config.SPOTGAMMA_API_KEY
        self.bookmap_connection_info: Dict[str, Any] = config.BOOKMAP_CONNECTION_INFO
        # TODO: Implement actual WebSocket connections for SpotGamma and Bookmap

    def load_historical_ohlcv(self, filepath: Optional[str] = None) -> Optional[pd.DataFrame]:
        """
        Loads 1-minute OHLCV data from a CSV file.

        Args:
            filepath (Optional[str]): Path to the OHLCV CSV file.
                                      If None, uses OHLCV_PATH from config.

        Returns:
            Optional[pd.DataFrame]: DataFrame with OHLCV data, or None if loading fails.
                                    Expected columns: 'timestamp', 'open', 'high', 'low', 'close', 'volume'.
                                    'timestamp' should be parsable by pd.to_datetime.
        """
        if filepath is None:
            filepath = config.OHLCV_PATH

        if not filepath:
            logger.error("OHLCV filepath is not provided or configured.")
            return None

        logger.info(f"Loading historical OHLCV data from: {filepath}")
        try:
            df = pd.read_csv(filepath)
            if 'timestamp' not in df.columns:
                # Try to find a date/time column if 'timestamp' is missing
                for col in df.columns:
                    if 'date' in col.lower() or 'time' in col.lower():
                        df.rename(columns={col: 'timestamp'}, inplace=True)
                        break
                else:
                    logger.error("Timestamp column not found in OHLCV data.")
                    return None

            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)

            # Ensure required columns are present and have correct dtypes
            required_cols = {'open': np.float64, 'high': np.float64, 'low': np.float64, 'close': np.float64, 'volume': np.int64}
            for col, dtype in required_cols.items():
                if col not in df.columns:
                    logger.error(f"Required column '{col}' not found in OHLCV data.")
                    return None
                try:
                    df[col] = df[col].astype(dtype)
                except ValueError:
                    logger.error(f"Could not convert column '{col}' to {dtype}.")
                    return None

            logger.info(f"Successfully loaded {len(df)} rows of OHLCV data.")
            return df.sort_index()
        except FileNotFoundError:
            logger.error(f"OHLCV file not found at: {filepath}")
            return None
        except Exception as e:
            logger.error(f"Error loading OHLCV data from {filepath}: {e}", exc_info=True)
            return None

    def synthesize_delta(self, ohlcv_df: pd.DataFrame) -> pd.DataFrame:
        """
        Synthesizes delta from 1-minute OHLCV data.
        Delta = Sum of buy volumes - Sum of sell volumes within each bar.

        Method 1: If 'buy_volume' and 'sell_volume' columns exist.
        Method 2: If not, infers buy/sell based on price change relative to previous bar's close.
                  - If close > prev_close, volume is considered buy_volume.
                  - If close < prev_close, volume is considered sell_volume.
                  - If close == prev_close, volume is split or assigned based on some rule (e.g., half/half or to previous trend).
                    For simplicity, we'll assign it based on the direction of the previous non-zero delta.

        Args:
            ohlcv_df (pd.DataFrame): DataFrame with 'open', 'high', 'low', 'close', 'volume'.
                                     Index must be a DatetimeIndex.

        Returns:
            pd.DataFrame: Original DataFrame with an additional 'delta' column.
        """
        if not isinstance(ohlcv_df, pd.DataFrame) or ohlcv_df.empty:
            logger.warning("Cannot synthesize delta from empty or invalid DataFrame.")
            return ohlcv_df

        df = ohlcv_df.copy()
        logger.info("Synthesizing delta...")

        if not config.SYNTH_DELTA_USE_PRICE_CHANGE_METHOD and \
           'buy_volume' in df.columns and 'sell_volume' in df.columns:
            logger.info("Synthesizing delta using 'buy_volume' and 'sell_volume' columns.")
            try:
                df['buy_volume'] = df['buy_volume'].astype(np.int64)
                df['sell_volume'] = df['sell_volume'].astype(np.int64)
                df['delta'] = df['buy_volume'] - df['sell_volume']
            except Exception as e:
                logger.error(f"Error using buy/sell volume columns for delta: {e}. Falling back to price change method.")
                config.SYNTH_DELTA_USE_PRICE_CHANGE_METHOD = True # Fallback

        if config.SYNTH_DELTA_USE_PRICE_CHANGE_METHOD or 'delta' not in df.columns:
            logger.info(f"Synthesizing delta using price change method (price_col: '{config.SYNTH_DELTA_PRICE_COL}', volume_col: '{config.SYNTH_DELTA_TRADE_SIZE_COL}').")
            if config.SYNTH_DELTA_PRICE_COL not in df.columns:
                logger.error(f"Price column '{config.SYNTH_DELTA_PRICE_COL}' for delta synthesis not found.")
                df['delta'] = 0
                return df
            if config.SYNTH_DELTA_TRADE_SIZE_COL not in df.columns:
                logger.error(f"Volume column '{config.SYNTH_DELTA_TRADE_SIZE_COL}' for delta synthesis not found.")
                df['delta'] = 0
                return df

            price_diff = df[config.SYNTH_DELTA_PRICE_COL].diff()

            # Estimate signed volume
            # If price increases, assume volume is buying pressure
            # If price decreases, assume volume is selling pressure
            # If price is unchanged, delta is zero for that bar (simplification)
            # A more complex rule could be: assign to direction of last tick, or previous bar's delta sign.
            df['delta'] = np.where(price_diff > 0, df[config.SYNTH_DELTA_TRADE_SIZE_COL],
                                np.where(price_diff < 0, -df[config.SYNTH_DELTA_TRADE_SIZE_COL], 0))

            # Handle the first row (NaN delta due to diff())
            if not df.empty:
                df['delta'].iloc[0] = 0 # Assume zero delta for the very first bar

        df['delta'] = df['delta'].fillna(0).astype(np.int64)
        logger.info("Delta synthesis complete.")
        return df

    def connect_spotgamma(self) -> None:
        """
        Placeholder for connecting to SpotGamma real-time feed.
        """
        if not self.spotgamma_api_key:
            logger.warning("SpotGamma API key not configured. Real-time feed unavailable.")
            return
        logger.info("Attempting to connect to SpotGamma...")
        # TODO: Implement WebSocket client for SpotGamma
        # Example: self.sg_client = SpotGammaClient(api_key=self.spotgamma_api_key, ...)
        #          self.sg_client.connect()
        #          self.sg_client.subscribe_vol_data(config.TRADING_SYMBOL)
        #          self.sg_client.subscribe_surface_data(config.TRADING_SYMBOL)
        pass

    def connect_bookmap(self) -> None:
        """
        Placeholder for connecting to Bookmap real-time feed or loading historical bundle.
        """
        logger.info("Attempting to connect to Bookmap...")
        # TODO: Implement Bookmap connection logic (e.g., via API, WebSocket, or reading bundle)
        # Example: self.bm_client = BookmapClient(connection_info=self.bookmap_connection_info, ...)
        #          self.bm_client.connect()
        #          self.bm_client.subscribe_order_flow(config.TRADING_SYMBOL)
        pass

    def get_realtime_data(self) -> Optional[Dict[str, Any]]:
        """
        Placeholder for fetching the latest real-time data snapshot.
        This would be called periodically by the main bot loop.

        Returns:
            Optional[Dict[str, Any]]: A dictionary containing latest market data
                                      (e.g., order book, spotgamma levels, trades).
                                      Returns None if data is not available.
        """
        # TODO: Retrieve data from self.sg_client and self.bm_client
        #       Combine and structure the data as needed by the strategy.
        # Example:
        # latest_bookmap_data = self.bm_client.get_latest_data()
        # latest_spotgamma_data = self.sg_client.get_latest_data()
        # return {"bookmap": latest_bookmap_data, "spotgamma": latest_spotgamma_data}
        logger.debug("Fetching real-time data (placeholder).")
        return None

    def close_connections(self) -> None:
        """Closes any active data feed connections."""
        logger.info("Closing data feed connections...")
        # TODO: Implement disconnection logic for SpotGamma and Bookmap clients
        # if hasattr(self, 'sg_client') and self.sg_client:
        #     self.sg_client.disconnect()
        # if hasattr(self, 'bm_client') and self.bm_client:
        #     self.bm_client.disconnect()
        pass

if __name__ == '__main__':
    # Example Usage (for testing this module)
    # Create a dummy CSV for testing
    dummy_data = {
        'timestamp': pd.to_datetime(['2023-01-01 09:30:00', '2023-01-01 09:31:00', '2023-01-01 09:32:00', '2023-01-01 09:33:00']),
        'open': [15000.0, 15001.0, 15000.5, 15002.0],
        'high': [15002.0, 15001.5, 15001.0, 15003.0],
        'low': [14999.0, 15000.0, 15000.0, 15001.0],
        'close': [15001.0, 15000.5, 15002.0, 15001.5],
        'volume': [100, 120, 80, 150],
        # Optional columns for alternative delta synthesis:
        # 'buy_volume': [60, 50, 40, 90],
        # 'sell_volume': [40, 70, 40, 60]
    }
    dummy_df = pd.DataFrame(dummy_data)
    dummy_csv_path = "dummy_ohlcv.csv"
    dummy_df.to_csv(dummy_csv_path, index=False)

    # Set OHLCV_PATH in config (or use environment variable)
    config.OHLCV_PATH = dummy_csv_path
    # config.SYNTH_DELTA_USE_PRICE_CHANGE_METHOD = False # Test this path if you have buy/sell volume

    feeder = DataFeeds()

    # Test loading historical data
    ohlcv_data = feeder.load_historical_ohlcv()
    if ohlcv_data is not None:
        print("Loaded OHLCV Data:")
        print(ohlcv_data.head())
        print(f"\nData types:\n{ohlcv_data.dtypes}")

        # Test delta synthesis
        data_with_delta = feeder.synthesize_delta(ohlcv_data)
        print("\nData with Synthesized Delta:")
        print(data_with_delta.head())
        if 'delta' in data_with_delta.columns:
            print(f"\nDelta data type: {data_with_delta['delta'].dtype}")

    # Clean up dummy file
    try:
        os.remove(dummy_csv_path)
    except OSError as e:
        logger.warning(f"Could not remove dummy CSV {dummy_csv_path}: {e}")

    # Test placeholder connections (will just log messages)
    feeder.connect_spotgamma()
    feeder.connect_bookmap()
    latest_data = feeder.get_realtime_data()
    print(f"\nLatest real-time data (placeholder): {latest_data}")
    feeder.close_connections()

    # Test loading with a non-existent file
    logger.info("\nTesting with non-existent file path:")
    config.OHLCV_PATH = "non_existent_file.csv"
    non_existent_data = feeder.load_historical_ohlcv()
    assert non_existent_data is None, "Should return None for non-existent file"
    logger.info("Test with non-existent file path completed as expected.")

    # Test loading with a file that's missing required columns
    logger.info("\nTesting with a file missing required columns:")
    missing_cols_data = {'timestamp': pd.to_datetime(['2023-01-01 09:30:00']), 'open': [15000.0]}
    missing_cols_df = pd.DataFrame(missing_cols_data)
    missing_cols_csv_path = "missing_cols_ohlcv.csv"
    missing_cols_df.to_csv(missing_cols_csv_path, index=False)
    config.OHLCV_PATH = missing_cols_csv_path
    bad_data = feeder.load_historical_ohlcv()
    assert bad_data is None, "Should return None for data missing required columns"
    try:
        os.remove(missing_cols_csv_path)
    except OSError as e:
        logger.warning(f"Could not remove dummy CSV {missing_cols_csv_path}: {e}")
    logger.info("Test with missing columns completed as expected.")

    logger.info("data_feeds.py module tests finished.")
