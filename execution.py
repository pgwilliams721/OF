# execution.py
# Handles order execution (paper/live) and risk management.

import logging
from typing import Dict, Any, Optional # Removed Union
import time
import pandas as pd # For potential position tracking

# Third-party imports for live trading (placeholders)
# from ib_insync import IB, Stock, Order as IBOrder, Trade as IBTrade
# import rithmic             # Fictional Rithmic library

# Local imports
try:
    import config
except ImportError:
    # Mock config for standalone testing
    class MockConfig:
        EXECUTION_MODE = "paper"
        TRADING_SYMBOL = "MNQ"
        PROP_FIRM_MAX_DAILY_LOSS_PERCENT = 0.02
        PROP_FIRM_ACCOUNT_BALANCE = 100000
        PROP_FIRM_MAX_DRAWDOWN_PERCENT = 0.05 # Not used in pre-check yet, but good to have
        LOG_LEVEL = "INFO"
        MIN_PRICE_INCREMENT = 0.25

        # IBKR/Rithmic placeholders (not used in paper trading)
        IBKR_HOST = '127.0.0.1'
        IBKR_PORT = 7497
        IBKR_CLIENT_ID = 1
        RITHMIC_USER = "USER"
        RITHMIC_PASSWORD = "PASSWORD"
        RITHMIC_SYSTEM_NAME = "SYSTEM"
        RITHMIC_GATEWAY = "GATEWAY"

    config = MockConfig()

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

class ExecutionHandler:
    """
    Handles order placement, modification, cancellation, and position tracking.
    Includes a risk gatekeeper to check orders against prop firm rules.
    """

    def __init__(self, account_balance: float = config.PROP_FIRM_ACCOUNT_BALANCE) -> None:
        """
        Initializes the ExecutionHandler.

        Args:
            account_balance (float): Initial account balance.
        """
        self.mode: str = config.EXECUTION_MODE
        self.symbol: str = config.TRADING_SYMBOL
        self.min_price_increment: float = config.MIN_PRICE_INCREMENT

        # Risk management state
        self.account_balance: float = account_balance
        self.initial_balance_today: float = account_balance # Resets daily
        self.max_daily_loss_amount: float = self.initial_balance_today * config.PROP_FIRM_MAX_DAILY_LOSS_PERCENT
        self.todays_pnl: float = 0.0
        self.daily_loss_breached: bool = False

        # Position tracking (simplified for paper trading)
        self.current_position_size: int = 0  # Number of contracts, positive for long, negative for short
        self.average_entry_price: float = 0.0
        self.open_orders: Dict[str, Dict[str, Any]] = {} # order_id -> order_details
        self.trade_log: pd.DataFrame = pd.DataFrame(columns=[
            'timestamp', 'symbol', 'action', 'quantity', 'price', 'order_type', 'pnl', 'commission'
        ]) # For paper trading P&L

        # Live trading clients (placeholders)
        self.ib_client: Optional[Any] = None # Placeholder for IB client
        self.rithmic_client: Optional[Any] = None # Placeholder for Rithmic client

        if self.mode == "live":
            self._connect_live_brokers()

        logger.info(f"ExecutionHandler initialized in '{self.mode}' mode. Account Balance: ${self.account_balance:.2f}")
        logger.info(f"Max Daily Loss Threshold: ${self.max_daily_loss_amount:.2f}")

    def _connect_live_brokers(self) -> None:
        """Connects to live trading brokers (IBKR, Rithmic) based on config."""
        # TODO: Implement actual connection logic for IBKR and Rithmic
        logger.info("Attempting to connect to live brokers...")
        try:
            # Example for IBKR (using ib_insync)
            # self.ib_client = IB()
            # self.ib_client.connect(config.IBKR_HOST, config.IBKR_PORT, clientId=config.IBKR_CLIENT_ID)
            # logger.info("Connected to Interactive Brokers.")
            pass
        except Exception as e:
            logger.error(f"Failed to connect to Interactive Brokers: {e}", exc_info=True)
            # Potentially fall back to paper or halt

        try:
            # Example for Rithmic (fictional)
            # self.rithmic_client = rithmic.connect(
            #     user=config.RITHMIC_USER,
            #     password=config.RITHMIC_PASSWORD,
            #     system_name=config.RITHMIC_SYSTEM_NAME,
            #     gateway=config.RITHMIC_GATEWAY
            # )
            # logger.info("Connected to Rithmic.")
            pass
        except Exception as e:
            logger.error(f"Failed to connect to Rithmic: {e}", exc_info=True)
            # Potentially fall back to paper or halt

        if not self.ib_client and not self.rithmic_client:
            logger.warning("No live broker connections established. Live trading will not be possible.")


    def reset_daily_state(self, current_balance: Optional[float] = None) -> None:
        """Resets daily loss limits and P&L tracking, e.g., at start of new trading day."""
        if current_balance is not None:
            self.account_balance = current_balance # Update if account balance changed overnight

        self.initial_balance_today = self.account_balance
        self.max_daily_loss_amount = self.initial_balance_today * config.PROP_FIRM_MAX_DAILY_LOSS_PERCENT
        self.todays_pnl = 0.0
        self.daily_loss_breached = False
        logger.info(f"Daily state reset. New initial balance: ${self.initial_balance_today:.2f}, Max daily loss: ${self.max_daily_loss_amount:.2f}")

    def _risk_gatekeeper(self, order_type: str, quantity: int, price: float, stop_loss_price: Optional[float]) -> bool:
        """
        Checks if the proposed order violates prop firm rules.
        Specifically, checks potential loss against daily loss limit.

        Args:
            order_type (str): 'BUY' or 'SELL'.
            quantity (int): Number of contracts.
            price (float): Entry price of the order.
            stop_loss_price (Optional[float]): Stop-loss price for the order.

        Returns:
            bool: True if order passes risk checks, False otherwise.
        """
        if self.daily_loss_breached:
            logger.warning("Risk Gate: Daily loss limit already breached. No new trades allowed.")
            return False

        if stop_loss_price is None:
            logger.warning("Risk Gate: No stop-loss price provided. Cannot assess risk. Order rejected for safety.")
            # Or, assume a default very wide stop for risk calculation, but rejecting is safer
            # For MNQ, with high leverage, a missing SL is very risky.
            return False

        potential_loss_per_contract: float = 0.0
        # MNQ contract size for P&L calculation (points * multiplier)
        # For NQ, 1 point = $20. For MNQ, 1 point = $2.
        # This should be configured or passed in. Assuming $2 per point for MNQ.
        point_value = 2.0 # TODO: Make this configurable based on symbol

        if order_type.upper() == 'BUY':
            potential_loss_per_contract = (price - stop_loss_price) * point_value
        elif order_type.upper() == 'SELL':
            potential_loss_per_contract = (stop_loss_price - price) * point_value
        else:
            logger.error(f"Risk Gate: Unknown order type '{order_type}'.")
            return False

        if potential_loss_per_contract <= 0:
            # This implies stop_loss_price is invalid (e.g. SL for buy is above entry)
            # Or it's a very tight SL that might be at or better than entry.
            # For safety, we can allow it if it's not negative (which would be profit).
            # If it's zero (SL at entry), risk is minimal (slippage/commission).
            logger.info(f"Risk Gate: Potential loss per contract is zero or negative (profit): ${potential_loss_per_contract:.2f}. Assuming valid SL setup.")
            potential_loss_this_trade = 0 # Or a small amount for commission/slippage
        else:
            potential_loss_this_trade = potential_loss_per_contract * quantity

        # Max allowable loss for this trade = Max Daily Loss - Current Day's Loss
        # Ensure current day's loss is negative if it's a loss.
        remaining_daily_loss_allowance = self.max_daily_loss_amount - abs(min(0, self.todays_pnl))

        if potential_loss_this_trade > remaining_daily_loss_allowance * 0.80: # Using 80% threshold from prompt
            logger.warning(f"Risk Gate: Potential loss for this trade (${potential_loss_this_trade:.2f}) "
                           f"exceeds 80% of remaining daily loss allowance (${remaining_daily_loss_allowance * 0.80:.2f}). Order rejected.")
            return False

        logger.info(f"Risk Gate: Order passed. Potential loss: ${potential_loss_this_trade:.2f}, "
                    f"Remaining daily allowance (80%): ${remaining_daily_loss_allowance * 0.80:.2f}")
        return True

    def _generate_order_id(self) -> str:
        """Generates a unique order ID."""
        return f"paper_{int(time.time() * 1000)}"

    def _update_paper_position(self, action: str, quantity: int, price: float, commission_per_contract: Optional[float] = None):
        """
        Updates paper trading position and P&L.
        Uses commission from config by default.
        """
        if commission_per_contract is None:
            commission_per_contract = config.BACKTEST_COMMISSION_PER_CONTRACT

        trade_pnl = 0.0
        commission = quantity * commission_per_contract

        if self.current_position_size == 0: # Opening a new position
            self.average_entry_price = price
            self.current_position_size = quantity if action.upper() == 'BUY' else -quantity
        else: # Modifying or closing an existing position
            if (action.upper() == 'BUY' and self.current_position_size < 0) or \
               (action.upper() == 'SELL' and self.current_position_size > 0): # Closing or reducing opposite position

                point_value = 2.0 # MNQ specific
                closed_quantity = min(quantity, abs(self.current_position_size))

                if self.current_position_size > 0: # Closing a long
                    trade_pnl = (price - self.average_entry_price) * closed_quantity * point_value
                else: # Closing a short
                    trade_pnl = (self.average_entry_price - price) * closed_quantity * point_value

                self.todays_pnl += (trade_pnl - commission) # P&L net of commission
                self.account_balance += (trade_pnl - commission)

                logger.info(f"Closed {closed_quantity} contracts at {price}. P&L for this part: ${trade_pnl - commission:.2f} (Raw P&L: ${trade_pnl:.2f}, Comm: ${commission:.2f})")

                self.current_position_size += closed_quantity if action.upper() == 'SELL' else -closed_quantity # Reduce position size

                if self.current_position_size == 0:
                    self.average_entry_price = 0.0

                # If the order was larger than the current position, it flips it.
                remaining_quantity = quantity - closed_quantity
                if remaining_quantity > 0:
                    self.average_entry_price = price # New entry price for the flipped portion
                    self.current_position_size = remaining_quantity if action.upper() == 'BUY' else -remaining_quantity
                    logger.info(f"Position flipped. New position: {self.current_position_size} at {self.average_entry_price}")

            elif (action.upper() == 'BUY' and self.current_position_size > 0) or \
                 (action.upper() == 'SELL' and self.current_position_size < 0): # Adding to existing position
                new_total_value = (self.average_entry_price * abs(self.current_position_size)) + (price * quantity)
                self.current_position_size += quantity if action.upper() == 'BUY' else -quantity
                self.average_entry_price = new_total_value / abs(self.current_position_size)
                # Commission for adding to position also affects P&L if realized later or by fees
                self.todays_pnl -= commission
                self.account_balance -= commission
                logger.info(f"Added to position. New size: {self.current_position_size}, Avg Price: {self.average_entry_price:.2f}")
            else: # Should not happen if logic is correct (e.g. buy when already short by more)
                 logger.error("Paper trading logic error in position update.")


        # Log the trade
        log_entry = {
            'timestamp': pd.Timestamp.now(tz=config.TIMEZONE if config.TIMEZONE else None),
            'symbol': self.symbol, 'action': action.upper(), 'quantity': quantity,
            'price': price, 'order_type': 'MARKET', # Assuming market for paper simplicity
            'pnl': trade_pnl - commission, 'commission': commission
        }
        self.trade_log = pd.concat([self.trade_log, pd.DataFrame([log_entry])], ignore_index=True)

        logger.info(f"Paper position updated: Size={self.current_position_size}, AvgPrice={self.average_entry_price:.2f}, Today's PnL: ${self.todays_pnl:.2f}, Account Balance: ${self.account_balance:.2f}")

        if self.todays_pnl < -self.max_daily_loss_amount:
            self.daily_loss_breached = True
            logger.critical(f"DAILY LOSS LIMIT BREACHED! Today's P&L: ${self.todays_pnl:.2f}, Max Loss: ${self.max_daily_loss_amount:.2f}")
            # In a live system, might liquidate all positions and halt trading.
            self.liquidate_all_positions("Daily Loss Limit Breached")


    def place_order(self, order_type: str, quantity: int, price: Optional[float] = None,
                    stop_loss_price: Optional[float] = None, take_profit_price: Optional[float] = None,
                    order_meta: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """
        Places an order (market, limit, stop). Includes risk check.

        Args:
            order_type (str): 'BUY' or 'SELL'.
            quantity (int): Number of contracts. Must be positive.
            price (Optional[float]): Limit price for limit orders, None for market orders.
                                     For paper trading, market orders use this as execution price.
            stop_loss_price (Optional[float]): Price for the stop-loss order.
            take_profit_price (Optional[float]): Price for the take-profit order.
            order_meta (Optional[Dict[str, Any]]): Additional info (e.g., strategy name).

        Returns:
            Optional[str]: Order ID if placed successfully, None otherwise.
        """
        if quantity <= 0:
            logger.error("Order quantity must be positive.")
            return None

        entry_price_for_risk_check = price if price is not None else self.get_current_market_price() # Needs implementation
        if entry_price_for_risk_check is None:
            logger.error("Cannot determine entry price for risk check. Order rejected.")
            return None


        if not self._risk_gatekeeper(order_type, quantity, entry_price_for_risk_check, stop_loss_price):
            logger.warning(f"Order rejected by risk gatekeeper: {order_type} {quantity} {self.symbol}")
            return None

        order_id = self._generate_order_id()

        if self.mode == "paper":
            # Simulate market order execution for paper trading
            # For simplicity, assume market orders fill at the given 'price' if provided,
            # or a simulated fill price.
            simulated_fill_price = price if price is not None else entry_price_for_risk_check # Use the checked price

            logger.info(f"Paper Trading: Placing {order_type} order for {quantity} {self.symbol} at ~{simulated_fill_price:.2f}. Order ID: {order_id}")
            # In a more complex paper trader, you might simulate slippage or partial fills.
            self._update_paper_position(order_type, quantity, simulated_fill_price)

            # Store "open" SL/TP orders if provided (for paper simulation)
            # These aren't real orders but tracked for simulated execution later
            self.open_orders[order_id] = {
                "type": order_type, "quantity": quantity, "entry_price": simulated_fill_price,
                "sl": stop_loss_price, "tp": take_profit_price, "status": "FILLED", # Main order is filled
                "meta": order_meta or {}
            }
            if stop_loss_price:
                logger.info(f"Paper Trading: Associated Stop Loss for {order_id} at {stop_loss_price:.2f}")
            if take_profit_price:
                logger.info(f"Paper Trading: Associated Take Profit for {order_id} at {take_profit_price:.2f}")
            return order_id

        elif self.mode == "live":
            # TODO: Implement live order placement with IBKR/Rithmic
            # This would involve creating broker-specific order objects and sending them.
            # Example (very simplified for IB):
            # if self.ib_client and self.ib_client.isConnected():
            #     contract = Stock(self.symbol, 'FUT', 'CME') # Adjust for MNQ
            #     ib_order = IBOrder()
            #     ib_order.action = order_type.upper()
            #     ib_order.totalQuantity = quantity
            #     if price: # Limit order
            #         ib_order.orderType = "LMT"
            #         ib_order.lmtPrice = price
            #     else: # Market order
            #         ib_order.orderType = "MKT"

            #     # Bracket order for SL/TP (example)
            #     if stop_loss_price or take_profit_price:
            #         bracket_orders = []
            #         parent_trade = self.ib_client.placeOrder(contract, ib_order)
            #         logger.info(f"Live order submitted to IB: {parent_trade.orderStatus.status}, ID: {parent_trade.order.permId}")
            #         # Create SL and TP orders linked to parent_trade.order.orderId
            #         # ...
            #         return str(parent_trade.order.permId) # Or some internal ID mapping

            #     else: # Simple order
            #         trade = self.ib_client.placeOrder(contract, ib_order)
            #         logger.info(f"Live order submitted to IB: {trade.orderStatus.status}, ID: {trade.order.permId}")
            #         return str(trade.order.permId)
            # else:
            #     logger.error("IB client not connected. Cannot place live order.")
            #     return None
            logger.warning("Live order placement not yet implemented.")
            return None

        return None


    def check_paper_sl_tp(self, current_market_price: float) -> None:
        """
        For paper trading: checks if any open SL/TP levels have been hit.
        This should be called with each new market price update (e.g., each bar).
        """
        if self.mode != "paper" or not self.open_orders or self.current_position_size == 0:
            return

        # Iterate over a copy of order_ids as dictionary might change
        executed_order_ids_this_tick = []

        for order_id, order_details in list(self.open_orders.items()):
            if order_details.get("status") != "FILLED": # Only check SL/TP for filled parent orders
                continue

            sl_price = order_details.get("sl")
            tp_price = order_details.get("tp")
            position_entry_price = order_details.get("entry_price")
            position_quantity = order_details.get("quantity") # Original quantity of this specific order/fill

            # Determine the part of overall position this order_id relates to.
            # This is simplified. A real system might have multiple fills composing a position.
            # Here, we assume each `place_order` call results in a "trade lot" whose SL/TP we track.
            # And this only works if one order is open at a time.

            # For simplicity, assume SL/TP applies to the entire current position
            # if this order_id was the one that opened/defined it.
            # This logic needs to be more robust if multiple orders are open or contribute to a position.

            if self.current_position_size == 0: # No position to manage SL/TP for
                if order_id in self.open_orders: executed_order_ids_this_tick.append(order_id) # Clean up
                continue


            # Long position checks
            if self.current_position_size > 0:
                if sl_price and current_market_price <= sl_price:
                    logger.info(f"Paper Trading: Stop Loss hit for LONG order {order_id} at {sl_price:.2f} (Market: {current_market_price:.2f}).")
                    self._update_paper_position('SELL', abs(self.current_position_size), sl_price) # Close entire position
                    executed_order_ids_this_tick.append(order_id) # Mark this "bracket" as done
                    # In a real system, might only close the portion related to this order_id
                elif tp_price and current_market_price >= tp_price:
                    logger.info(f"Paper Trading: Take Profit hit for LONG order {order_id} at {tp_price:.2f} (Market: {current_market_price:.2f}).")
                    self._update_paper_position('SELL', abs(self.current_position_size), tp_price)
                    executed_order_ids_this_tick.append(order_id)

            # Short position checks
            elif self.current_position_size < 0:
                if sl_price and current_market_price >= sl_price:
                    logger.info(f"Paper Trading: Stop Loss hit for SHORT order {order_id} at {sl_price:.2f} (Market: {current_market_price:.2f}).")
                    self._update_paper_position('BUY', abs(self.current_position_size), sl_price) # Close entire position
                    executed_order_ids_this_tick.append(order_id)
                elif tp_price and current_market_price <= tp_price:
                    logger.info(f"Paper Trading: Take Profit hit for SHORT order {order_id} at {tp_price:.2f} (Market: {current_market_price:.2f}).")
                    self._update_paper_position('BUY', abs(self.current_position_size), tp_price)
                    executed_order_ids_this_tick.append(order_id)

            # If position is now flat due to SL/TP, clear all open SL/TP orders
            if self.current_position_size == 0 and executed_order_ids_this_tick:
                logger.info("Position is flat, clearing all related paper SL/TP orders.")
                for oid in list(self.open_orders.keys()): # Iterate again if some orders were related to same flat position
                    if self.open_orders[oid].get("sl") or self.open_orders[oid].get("tp"):
                        if oid not in executed_order_ids_this_tick: # Avoid double removal if already processed
                           executed_order_ids_this_tick.append(oid)


        for oid in executed_order_ids_this_tick:
            if oid in self.open_orders:
                # self.open_orders[oid]['status'] = 'CLOSED_BY_SLTP' # Or just remove
                del self.open_orders[oid]
                logger.debug(f"Removed paper SL/TP tracking for order {oid}.")


    def get_current_market_price(self) -> Optional[float]:
        """
        Retrieves the current market price for the trading symbol.
        In paper mode, this might be the last close from data feed.
        In live mode, it would be from the broker.
        """
        if self.mode == "paper":
            # This needs to be fed from the backtester or data feed simulation
            # For now, returning a placeholder.
            # In a backtest, this would be data.iloc[current_bar_index]['close']
            logger.warning("Paper mode: get_current_market_price() needs external price source. Returning None.")
            return None
        elif self.mode == "live":
            # TODO: Implement fetching live market price from IBKR/Rithmic
            # if self.ib_client and self.ib_client.isConnected():
            #     contract = Stock(self.symbol, 'FUT', 'CME') # Adjust for MNQ
            #     self.ib_client.reqMktData(contract, '', False, False)
            #     # Need to wait for ticker update, this is simplified
            #     ticker = self.ib_client.ticker(contract)
            #     if ticker and ticker.last:
            #         return ticker.last
            #     else: # Try midprice if last is not available
            #         if ticker and ticker.bid and ticker.ask:
            #            return (ticker.bid + ticker.ask) / 2
            logger.warning("Live mode: get_current_market_price() not implemented.")
            return None
        return None

    def liquidate_all_positions(self, reason: str = "Manual liquidation") -> None:
        """Closes all open positions immediately at market price."""
        logger.warning(f"LIQUIDATING ALL POSITIONS. Reason: {reason}")
        if self.current_position_size == 0:
            logger.info("No open positions to liquidate.")
            return

        market_price = self.get_current_market_price()
        if market_price is None:
            logger.error("Cannot liquidate positions: Failed to get current market price.")
            return

        if self.mode == "paper":
            if self.current_position_size > 0: # Long position
                logger.info(f"Paper Trading: Liquidating LONG position of {self.current_position_size} at {market_price:.2f}")
                self._update_paper_position('SELL', self.current_position_size, market_price)
            elif self.current_position_size < 0: # Short position
                logger.info(f"Paper Trading: Liquidating SHORT position of {abs(self.current_position_size)} at {market_price:.2f}")
                self._update_paper_position('BUY', abs(self.current_position_size), market_price)

            # Clear any remaining SL/TP orders from self.open_orders
            self.open_orders.clear()
            logger.info("All paper SL/TP orders cleared due to liquidation.")

        elif self.mode == "live":
            # TODO: Implement live liquidation logic
            # This would involve sending market orders to close the current net position.
            # if self.current_position_size > 0:
            #     self.place_order('SELL', self.current_position_size) # Market order
            # elif self.current_position_size < 0:
            #     self.place_order('BUY', abs(self.current_position_size)) # Market order
            logger.warning("Live mode: liquidate_all_positions() not fully implemented.")

        logger.info(f"All positions liquidated. Current size: {self.current_position_size}")


    def get_position_info(self) -> Dict[str, Any]:
        """Returns current position information."""
        return {
            "symbol": self.symbol,
            "size": self.current_position_size,
            "average_entry_price": self.average_entry_price,
            "unrealized_pnl": self.calculate_unrealized_pnl(),
            "realized_pnl_today": self.todays_pnl
        }

    def calculate_unrealized_pnl(self, current_price: Optional[float] = None) -> float:
        """Calculates unrealized P&L for the current position."""
        if self.current_position_size == 0:
            return 0.0

        if current_price is None:
            current_price = self.get_current_market_price()

        if current_price is None:
            logger.warning("Cannot calculate unrealized P&L: current market price unavailable.")
            return 0.0 # Or raise an error, or return NaN

        point_value = 2.0 # MNQ specific
        unrealized_pnl = 0.0
        if self.current_position_size > 0: # Long
            unrealized_pnl = (current_price - self.average_entry_price) * self.current_position_size * point_value
        elif self.current_position_size < 0: # Short
            unrealized_pnl = (self.average_entry_price - current_price) * abs(self.current_position_size) * point_value

        return unrealized_pnl


    def disconnect(self) -> None:
        """Disconnects from brokers if in live mode."""
        if self.mode == "live":
            logger.info("Disconnecting from live brokers...")
            # if self.ib_client and self.ib_client.isConnected():
            #     self.ib_client.disconnect()
            #     logger.info("Disconnected from Interactive Brokers.")
            # if self.rithmic_client: # Add isConnected() or similar if available
            #     # self.rithmic_client.disconnect()
            #     logger.info("Disconnected from Rithmic (placeholder).")
            pass
        logger.info("ExecutionHandler disconnected/cleaned up.")


if __name__ == '__main__':
    # Example Usage (for testing this module)
    # Use a mock current price for paper trading tests
    MOCK_MARKET_PRICE = 15000.0

    class MockExecutionHandler(ExecutionHandler):
        def get_current_market_price(self) -> Optional[float]:
            # Override for testing without a live feed
            global MOCK_MARKET_PRICE
            logger.debug(f"Mock get_current_market_price returning: {MOCK_MARKET_PRICE}")
            return MOCK_MARKET_PRICE

    exec_handler = MockExecutionHandler(account_balance=100000)

    # Test daily state reset
    exec_handler.reset_daily_state()
    assert exec_handler.todays_pnl == 0.0
    assert not exec_handler.daily_loss_breached

    # Test risk gatekeeper
    print("\n--- Testing Risk Gatekeeper ---")
    # Max daily loss is 2% of 100k = $2000. 80% of that is $1600.
    # MNQ point value = $2. Stop distance 10 points = $20 risk per contract.
    # 1. Order that should pass
    MOCK_MARKET_PRICE = 15000.0
    pass_order = exec_handler._risk_gatekeeper('BUY', 10, 15000.0, 14990.0) # 10 contracts, 10 points SL = $200 risk
    assert pass_order is True
    print(f"Pass order result: {pass_order}")

    # 2. Order that should fail (too much risk for one trade)
    fail_order_risk = exec_handler._risk_gatekeeper('SELL', 100, 15000.0, 15010.0) # 100 contracts, 10 points SL = $2000 risk
    assert fail_order_risk is False
    print(f"Fail order (too much risk) result: {fail_order_risk}")

    # 3. Simulate some loss, then try another trade
    exec_handler.todays_pnl = -1000.0 # Manually set for testing
    print(f"Simulated Today's PnL: {exec_handler.todays_pnl}")
    # Remaining allowance for 80% rule: (2000 - 1000) * 0.8 = $800
    pass_order_after_loss = exec_handler._risk_gatekeeper('BUY', 10, 15000.0, 14990.0) # $200 risk, should pass
    assert pass_order_after_loss is True
    print(f"Pass order after loss result: {pass_order_after_loss}")

    fail_order_after_loss = exec_handler._risk_gatekeeper('BUY', 50, 15000.0, 14990.0) # $1000 risk, should fail
    assert fail_order_after_loss is False
    print(f"Fail order after loss result: {fail_order_after_loss}")

    # 4. Breach daily limit
    exec_handler.todays_pnl = -2001.0
    exec_handler.daily_loss_breached = True # This would be set by _update_paper_position normally
    print(f"Simulated Today's PnL (breached): {exec_handler.todays_pnl}")
    fail_order_breached = exec_handler._risk_gatekeeper('BUY', 1, 15000.0, 14990.0)
    assert fail_order_breached is False
    print(f"Fail order (limit breached) result: {fail_order_breached}")
    exec_handler.reset_daily_state(exec_handler.account_balance) # Reset for next tests

    # Test paper trading order placement and P&L
    print("\n--- Testing Paper Trading ---")
    # Buy 5 MNQ at 15000, SL 14990, TP 15020
    MOCK_MARKET_PRICE = 15000.0
    order_id1 = exec_handler.place_order('BUY', 5, MOCK_MARKET_PRICE, 14990.0, 15020.0)
    assert order_id1 is not None
    assert exec_handler.current_position_size == 5
    assert exec_handler.average_entry_price == 15000.0
    print(f"Position after BUY: Size={exec_handler.current_position_size}, AvgPrice={exec_handler.average_entry_price:.2f}")

    # Simulate price moving to TP
    MOCK_MARKET_PRICE = 15020.0
    exec_handler.check_paper_sl_tp(MOCK_MARKET_PRICE)
    assert exec_handler.current_position_size == 0 # Position should be closed
    # P&L: (15020 - 15000) * 5 contracts * $2/point = 20 * 5 * 2 = $200
    # Commission: 5 contracts * $0.50/contract = $2.50
    # Net P&L = 200 - 2.50 = $197.50
    expected_pnl = 197.50
    print(f"Today's PnL after TP: {exec_handler.todays_pnl:.2f} (Expected: {expected_pnl:.2f})")
    assert abs(exec_handler.todays_pnl - expected_pnl) < 0.01 # Check with tolerance

    # Sell 3 MNQ at 15010, SL 15020, TP 14990
    MOCK_MARKET_PRICE = 15010.0
    order_id2 = exec_handler.place_order('SELL', 3, MOCK_MARKET_PRICE, 15020.0, 14990.0)
    assert order_id2 is not None
    assert exec_handler.current_position_size == -3
    assert exec_handler.average_entry_price == 15010.0
    print(f"Position after SELL: Size={exec_handler.current_position_size}, AvgPrice={exec_handler.average_entry_price:.2f}")
    # Total P&L should now be $197.50 (from previous trade) - $1.50 (commission for this trade) = $196.00
    print(f"Today's PnL after opening short: {exec_handler.todays_pnl:.2f}")


    # Simulate price moving to SL
    MOCK_MARKET_PRICE = 15020.0
    exec_handler.check_paper_sl_tp(MOCK_MARKET_PRICE)
    assert exec_handler.current_position_size == 0 # Position should be closed
    # Loss for this trade: (15020 - 15010) * 3 contracts * $2/point = 10 * 3 * 2 = $60
    # Commission for this trade was already accounted for when opening ($1.50).
    # When closing via SL, another commission of $1.50 is incurred.
    # P&L for this specific trade: -$60 (market) - $1.50 (open comm) - $1.50 (close comm) = -$63.00
    # Total P&L: $197.50 (from first trade) - $63.00 (from second trade) = $134.50
    expected_total_pnl = 197.50 - (60 + 3*0.50 + 3*0.50) # PNL from trade 1 - (loss from trade 2 + commissions for trade 2)
    print(f"Today's PnL after SL: {exec_handler.todays_pnl:.2f} (Expected: {expected_total_pnl:.2f})")
    assert abs(exec_handler.todays_pnl - expected_total_pnl) < 0.01

    print("\nTrade Log:")
    print(exec_handler.trade_log)

    # Test liquidation
    print("\n--- Testing Liquidation ---")
    MOCK_MARKET_PRICE = 15000.0
    exec_handler.place_order('BUY', 2, MOCK_MARKET_PRICE, 14990.0, 15020.0) # Open a small position
    assert exec_handler.current_position_size == 2
    MOCK_MARKET_PRICE = 14995.0 # Price moves slightly
    exec_handler.liquidate_all_positions("End of test liquidation")
    assert exec_handler.current_position_size == 0
    # P&L from liquidation: (14995 - 15000) * 2 * $2 = -5 * 2 * 2 = -$20
    # Commissions: $0.50 * 2 (open) + $0.50 * 2 (close) = $2.00
    # Total P&L for this trade segment = -$20 - $2.00 = -$22.00
    # Overall P&L = $134.50 (from before) - $22.00 = $112.50
    expected_final_pnl = expected_total_pnl - (20 + 2*0.50 + 2*0.50)
    print(f"Today's PnL after liquidation: {exec_handler.todays_pnl:.2f} (Expected: {expected_final_pnl:.2f})")
    assert abs(exec_handler.todays_pnl - expected_final_pnl) < 0.01


    exec_handler.disconnect()
    logger.info("execution.py module tests finished.")
