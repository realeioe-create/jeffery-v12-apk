import os
import sys
import csv
import json
import time
import socket
import ssl
import threading
from datetime import datetime, timezone
import requests

socket.setdefaulttimeout(1.2)
ssl._create_default_https_context = ssl._create_unverified_context

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.utils import platform

try:
    from polymarket_us import PolymarketUS
except ImportError:
    PolymarketUS = None

Window.clearcolor = (0.07, 0.08, 0.11, 1)

# ==============================================================================
#  JEFFERY V12 DEFAULT PARAMETERS
# ==============================================================================
API_TIMEOUT_SEC = 1.0
MAX_BANKROLL_PCT = 0.20
MAX_SINGLE_TRADE_USD = 3.00
MIN_TRADE_USD = 1.00
SL_ESCALATION_STEP = 0.08
COOLDOWN_AFTER_LOSSES = 0
COOLDOWN_SECONDS = 0

STARTING_BANKROLL = 16.00
BET_AMOUNT_USD = 2.40

EARLY_START_SEC = 260
EARLY_ENTRY_SEC = 210
EARLY_SL = 0.39
EARLY_PANIC_SL = 0.41
EARLY_TP_RUNNER = 0.82

MID_ENTRY_SEC = 120
MID_SL = 0.40
MID_PANIC_SL = 0.49
MID_TP_RUNNER = 0.82

LATE_ENTRY_SEC = 75
LATE_MIN_BUY = 1.05
LATE_MAX_BUY = 1.05
LATE_SL = 0.56
LATE_PANIC_SL = 0.59
LATE_TP_RUNNER = 0.84

MAX_SL_DROP = 0.20
MAX_PANIC_DROP = 0.12
MAX_HOLD_SEC = 210
MAX_API_FREEZE_SEC = 20
TIME_STOP_MIN_BID = 0.45

BUY_FILL_BUFFER = 0.02
SELL_FILL_BUFFER = 0.03

USE_9MA_FILTER = True
MA_DIFF_MIN = 38.0
MIN_15M_RANGE = 35.0
MIN_MA_SLOPE = 18.0

COINBASE_URL = "https://" + ".".join(["api", "exchange", "coinbase", "com"]) + "/products/BTC-USD/candles"
COINBASE_TICKER_URL = "https://" + ".".join(["api", "exchange", "coinbase", "com"]) + "/products/BTC-USD/ticker"
KRAKEN_URL = "https://" + ".".join(["api", "kraken", "com"]) + "/0/public/OHLC"


class JefferyAndroidApp(App):
    def build(self):
        self.title = "Jeffery V12 Bot"
        self.running = False
        self.bot_thread = None

        self.data_dir = self.user_data_dir if platform == "android" else os.path.dirname(os.path.abspath(__file__))
        os.makedirs(self.data_dir, exist_ok=True)
        self.config_path = os.path.join(self.data_dir, "jeffery_config.json")
        self.csv_path = os.path.join(self.data_dir, "jeffery_v12_coinbase_trades.csv")

        cfg = self.load_config()
        self.dry_run = cfg.get("dry_run", True)
        self.entry_offset = round(cfg.get("entry_offset", 0.00), 2)
        self.api_key_id = cfg.get("key_id", "")
        self.api_secret = cfg.get("secret_key", "")

        if platform == "android":
            try:
                from android import mActivity
                from jnius import autoclass
                WindowManager = autoclass("android.view.WindowManager$LayoutParams")
                mActivity.getWindow().addFlags(WindowManager.FLAG_KEEP_SCREEN_ON)
            except Exception:
                pass

        root = BoxLayout(orientation="vertical", padding=14, spacing=10)

        header = Label(
            text="[b]JEFFERY V12 COINBASE — ANDROID[/b]",
            markup=True,
            font_size="20sp",
            size_hint_y=None,
            height=40,
            color=(0.2, 0.85, 0.55, 1),
        )
        root.add_widget(header)

        ctrl_grid = GridLayout(cols=2, spacing=8, size_hint_y=None, height=110)

        self.mode_btn = Button(
            text="MODE: PAPER (DRY RUN)" if self.dry_run else "MODE: LIVE TRADING",
            bold=True,
            background_normal="",
            background_color=(0.15, 0.45, 0.85, 1) if self.dry_run else (0.85, 0.2, 0.2, 1),
        )
        self.mode_btn.bind(on_press=self.toggle_mode)
        ctrl_grid.add_widget(self.mode_btn)

        self.run_btn = Button(
            text="START BOT",
            bold=True,
            background_normal="",
            background_color=(0.15, 0.7, 0.35, 1),
        )
        self.run_btn.bind(on_press=self.toggle_bot)
        ctrl_grid.add_widget(self.run_btn)

        adj_box = BoxLayout(orientation="horizontal", spacing=4)
        dec_btn = Button(text="-1c Entry", bold=True, background_normal="", background_color=(0.25, 0.28, 0.35, 1))
        inc_btn = Button(text="+1c Entry", bold=True, background_normal="", background_color=(0.25, 0.28, 0.35, 1))
        dec_btn.bind(on_press=lambda x: self.adjust_entry(-0.01))
        inc_btn.bind(on_press=lambda x: self.adjust_entry(0.01))
        adj_box.add_widget(dec_btn)
        adj_box.add_widget(inc_btn)
        ctrl_grid.add_widget(adj_box)

        self.band_lbl = Label(
            text=self.format_band_text(),
            font_size="13sp",
            color=(0.9, 0.9, 0.9, 1),
        )
        ctrl_grid.add_widget(self.band_lbl)
        root.add_widget(ctrl_grid)

        api_box = BoxLayout(orientation="vertical", spacing=6, size_hint_y=None, height=130)
        self.key_input = TextInput(
            text=self.api_key_id,
            hint_text="Polymarket US Key ID",
            multiline=False,
            size_hint_y=None,
            height=38,
        )
        self.sec_input = TextInput(
            text=self.api_secret,
            hint_text="Polymarket US Secret Key",
            password=True,
            multiline=False,
            size_hint_y=None,
            height=38,
        )
        save_btn = Button(
            text="SAVE API KEYS",
            size_hint_y=None,
            height=38,
            bold=True,
            background_normal="",
            background_color=(0.22, 0.32, 0.45, 1),
        )
        save_btn.bind(on_press=self.save_api_keys)

        api_box.add_widget(self.key_input)
        api_box.add_widget(self.sec_input)
        api_box.add_widget(save_btn)
        root.add_widget(api_box)

        self.status_lbl = Label(
            text="Status: IDLE | Bank: $16.00 | W:0 L:0",
            font_size="14sp",
            bold=True,
            size_hint_y=None,
            height=30,
            color=(1, 0.85, 0.3, 1),
        )
        root.add_widget(self.status_lbl)

        self.scroll = ScrollView(size_hint=(1, 1))
        self.log_lbl = Label(
            text="Ready. Enter API keys, set Paper/Live mode, and tap START BOT.\n",
            size_hint_y=None,
            halign="left",
            valign="top",
            font_size="12sp",
            color=(0.82, 0.92, 0.85, 1),
        )
        self.log_lbl.bind(texture_size=self.log_lbl.setter("size"))
        self.log_lbl.bind(width=lambda *x: setattr(self.log_lbl, "text_size", (self.scroll.width - 10, None)))
        self.scroll.add_widget(self.log_lbl)
        root.add_widget(self.scroll)

        return root

    def load_config(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_config(self):
        with open(self.config_path, "w") as f:
            json.dump({
                "dry_run": self.dry_run,
                "entry_offset": self.entry_offset,
                "key_id": self.api_key_id,
                "secret_key": self.api_secret,
            }, f)

    def format_band_text(self):
        e_min = round((0.45 + self.entry_offset) * 100)
        e_max = round((0.66 + self.entry_offset) * 100)
        m_min = round((0.49 + self.entry_offset) * 100)
        m_max = round((0.69 + self.entry_offset) * 100)
        return f"Early: {e_min}-{e_max}c | Mid: {m_min}-{m_max}c"

    def toggle_mode(self, _):
        if self.running:
            self.log("[BLOCK] Stop the bot before switching Paper / Live mode.")
            return
        self.dry_run = not self.dry_run
        self.mode_btn.text = "MODE: PAPER (DRY RUN)" if self.dry_run else "MODE: LIVE TRADING"
        self.mode_btn.background_color = (0.15, 0.45, 0.85, 1) if self.dry_run else (0.85, 0.2, 0.2, 1)
        self.save_config()
        self.log(f"[MODE] Switched to {'PAPER (DRY RUN)' if self.dry_run else 'LIVE TRADING'}")

    def adjust_entry(self, delta):
        self.entry_offset = round(max(-0.20, min(0.20, self.entry_offset + delta)), 2)
        self.band_lbl.text = self.format_band_text()
        self.save_config()
        self.log(f"[ENTRY BAND] Adjusted offset to {self.entry_offset*100:+.0f}c -> {self.band_lbl.text}")

    def save_api_keys(self, _):
        self.api_key_id = self.key_input.text.strip()
        self.api_secret = self.sec_input.text.strip()
        self.save_config()
        self.log("[CONFIG] Polymarket API keys saved securely on device.")

    def log(self, msg):
        def _append(_dt):
            lines = (self.log_lbl.text + msg + "\n").splitlines()[-80:]
            self.log_lbl.text = "\n".join(lines) + "\n"
            self.scroll.scroll_y = 0
        Clock.schedule_once(_append, 0)

    def update_status(self, text):
        Clock.schedule_once(lambda dt: setattr(self.status_lbl, "text", text), 0)

    def toggle_bot(self, _):
        if not self.running:
            if not self.api_key_id or not self.api_secret:
                self.log("[ERROR] Please enter and save your Polymarket Key ID and Secret Key first.")
                return
            if PolymarketUS is None:
                self.log("[ERROR] polymarket-us package not installed in build.")
                return
            self.running = True
            self.run_btn.text = "STOP BOT"
            self.run_btn.background_color = (0.85, 0.25, 0.25, 1)
            self.bot_thread = threading.Thread(target=self.run_bot_loop, daemon=True)
            self.bot_thread.start()
        else:
            self.running = False
            self.run_btn.text = "START BOT"
            self.run_btn.background_color = (0.15, 0.7, 0.35, 1)
    # ==========================================================================
    #  JEFFERY V12 TRADING ENGINE
    # ==========================================================================
    def _fetch_coinbase_candles(self):
        r = requests.get(COINBASE_URL, params={"granularity": 300}, headers={"User-Agent": "Mozilla/5.0"}, timeout=API_TIMEOUT_SEC)
        if r.status_code != 200 or not r.text.strip().startswith("["):
            return None
        raw = r.json()
        if not isinstance(raw, list) or len(raw) < 15:
            return None
        candles = list(reversed(raw[:15]))
        highs = [float(next(iter(c[2:3]))) for c in candles]
        lows = [float(next(iter(c[1:2]))) for c in candles]
        closes = [float(next(iter(c[4:5]))) for c in candles]
        try:
            tr = requests.get(COINBASE_TICKER_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=API_TIMEOUT_SEC)
            if tr.status_code == 200:
                live_p = float(tr.json().get("price", 0) or 0)
                if live_p > 0:
                    closes[-1] = live_p
                    highs[-1] = max(highs[-1], live_p)
                    lows[-1] = min(lows[-1], live_p)
        except Exception:
            pass
        return highs, lows, closes

    def _fetch_kraken_candles(self):
        r = requests.get(KRAKEN_URL, params={"pair": "XBTUSD", "interval": 5}, headers={"User-Agent": "Mozilla/5.0"}, timeout=API_TIMEOUT_SEC)
        if r.status_code != 200 or not r.text.strip().startswith("{"):
            return None
        candles = r.json().get("result", {}).get("XXBTZUSD", [])[-15:]
        if len(candles) < 15:
            return None
        highs = [float(next(iter(c[2:3]))) for c in candles]
        lows = [float(next(iter(c[3:4]))) for c in candles]
        closes = [float(next(iter(c[4:5]))) for c in candles]
        return highs, lows, closes

    def get_btc_trend_and_range(self):
        source = "CB-5M"
        parsed = None
        try:
            parsed = self._fetch_coinbase_candles()
        except Exception:
            parsed = None
        if parsed is None:
            source = "KRK-5M"
            try:
                parsed = self._fetch_kraken_candles()
            except Exception:
                parsed = None
        if parsed is None:
            return None, None, 0.0, 0.0, "ERR"
        highs, lows, closes = parsed
        btc = closes[-1]
        ma9_now = sum(closes[-9:]) / 9.0
        ma9_prev = sum(closes[-13:-4]) / 9.0
        return btc, ma9_now, round(ma9_now - ma9_prev, 1), round(highs[-1] - lows[-1], 1), source

    def log_trade_csv(self, tier, side, entry_p, exit_p, hold_sec, reason, pnl, bank_bal, btc_p, ma_gap, slope, rng15, src="CB"):
        exists = os.path.exists(self.csv_path)
        with open(self.csv_path, "a", newline="") as f:
            w = csv.writer(f)
            if not exists:
                w.writerow(["timestamp", "source", "tier", "side", "entry_c", "exit_c", "hold_sec", "reason", "pnl_usd", "bank_usd", "btc_price", "ma_gap", "slope", "rng_15m"])
            w.writerow([
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                src, tier, side, round(entry_p * 100, 1), round(exit_p * 100, 1),
                hold_sec, reason, round(pnl, 2), round(bank_bal, 2),
                round(btc_p, 2) if btc_p else 0, round(ma_gap, 2), round(slope, 2), round(rng15, 2)
            ])

    def get_dynamic_entry_band(self, sec_left):
        if sec_left > EARLY_START_SEC:
            return None, None, None, None, None, None
        if EARLY_ENTRY_SEC < sec_left <= EARLY_START_SEC:
            return "EARLY", round(0.45 + self.entry_offset, 3), round(0.66 + self.entry_offset, 3), EARLY_SL, EARLY_PANIC_SL, EARLY_TP_RUNNER
        elif sec_left > MID_ENTRY_SEC:
            return "MID", round(0.49 + self.entry_offset, 3), round(0.69 + self.entry_offset, 3), MID_SL, MID_PANIC_SL, MID_TP_RUNNER
        elif sec_left >= LATE_ENTRY_SEC:
            return "LATE", LATE_MIN_BUY, LATE_MAX_BUY, LATE_SL, LATE_PANIC_SL, LATE_TP_RUNNER
        return None, None, None, None, None, None

    def get_market(self, client):
        now = int(time.time())
        w_start = now - (now % 300)
        sec_left = (w_start + 300) - now
        dt = datetime.fromtimestamp(w_start, tz=timezone.utc).strftime("%Y-%m-%d-%H%Mz")
        base, slug = f"btc-updown-5m-{dt}", f"cpc-btc-updown-5m-{dt}"
        try:
            md = client.markets.bbo(slug).get("marketData") or {}
            if md.get("bestBid") or md.get("bestAsk"):
                return slug, w_start, sec_left, md
        except Exception:
            pass
        try:
            ev = client.events.retrieve_by_slug(base)
            mkts = (ev.get("event") or ev).get("markets") or []
            if mkts:
                m = mkts.pop(0)
                if m.get("bestBidQuote") or m.get("bestAskQuote"):
                    return m.get("slug", slug), w_start, sec_left, {
                        "bestBid": m.get("bestBidQuote"),
                        "bestAsk": m.get("bestAskQuote"),
                    }
        except Exception:
            pass
        return None, w_start, sec_left, None

    def fetch_live_balance(self, client, fallback):
        try:
            b = client.account.balances()
            d = b.get("balances", [b]) if isinstance(b, dict) else b
            item = next(iter(d), {}) if isinstance(d, list) else d
            val = item.get("currentBalance")
            if val is None:
                val = item.get("buyingPower")
            return round(float(val), 2) if val is not None else fallback
        except Exception:
            return fallback

    def compute_safe_bet_size(self, bank):
        pct_cap = round(bank * MAX_BANKROLL_PCT, 2)
        safe = min(BET_AMOUNT_USD, MAX_SINGLE_TRADE_USD, pct_cap)
        return safe if safe >= MIN_TRADE_USD else 0.0

    def place_buy(self, client, slug, side, shares, limit_price, ask_price, before_cash):
        if self.dry_run:
            cost = round(shares * ask_price, 2)
            self.log(f"[DRY BUY] {side} {shares}sh @ {ask_price*100:.1f}c (${cost:.2f})")
            return shares, ask_price, cost

        intent = "ORDER_INTENT_BUY_LONG" if side == "Up" else "ORDER_INTENT_BUY_SHORT"
        p = round(limit_price if side == "Up" else 1.0 - limit_price, 3)
        o = client.orders.create({
            "marketSlug": slug,
            "intent": intent,
            "type": "ORDER_TYPE_LIMIT",
            "price": {"value": f"{p:.3f}", "currency": "USD"},
            "quantity": shares,
            "tif": "TIME_IN_FORCE_IMMEDIATE_OR_CANCEL"
        })
        oid = (o.get("order") or o).get("id")
        self.log(f"[LIVE BUY] {side} {shares}sh (lim {limit_price*100:.1f}c) -> {oid}")
        time.sleep(0.75)
        after_cash = self.fetch_live_balance(client, before_cash)
        spent = round(before_cash - after_cash, 2)
        if spent >= 0.40:
            est_fill_price = min(limit_price, ask_price)
            return round(spent / est_fill_price, 2), est_fill_price, spent
        self.log("[P6 NO FILL] Cash unchanged - window locked.")
        return 0.0, 0.0, 0.0

    def place_sell(self, client, slug, side, shares, limit_price, before_cash):
        if self.dry_run:
            proceeds = round(shares * limit_price, 2)
            self.log(f"[DRY SELL] {side} {shares}sh @ {limit_price*100:.1f}c (+${proceeds:.2f})")
            return True, proceeds

        intent = "ORDER_INTENT_SELL_LONG" if side == "Up" else "ORDER_INTENT_SELL_SHORT"
        p = round(limit_price if side == "Up" else 1.0 - limit_price, 3)
        o = client.orders.create({
            "marketSlug": slug,
            "intent": intent,
            "type": "ORDER_TYPE_LIMIT",
            "price": {"value": f"{p:.3f}", "currency": "USD"},
            "quantity": shares,
            "tif": "TIME_IN_FORCE_IMMEDIATE_OR_CANCEL"
        })
        oid = (o.get("order") or o).get("id")
        self.log(f"[LIVE SELL] {side} {shares}sh @ {limit_price*100:.1f}c -> {oid}")
        for _ in range(2):
            time.sleep(0.75)
            after_cash = self.fetch_live_balance(client, before_cash)
            received = round(after_cash - before_cash, 2)
            if received >= 0.20:
                return True, received
        return False, 0.0

    def run_bot_loop(self):
        self.log(f"Starting Jeffery V12 (DRY_RUN={self.dry_run})...")
        client = PolymarketUS(key_id=self.api_key_id, secret_key=self.api_secret)
        bank = STARTING_BANKROLL if self.dry_run else self.fetch_live_balance(client, STARTING_BANKROLL)
        session_start_bank = bank
        attempted_windows = set()
        pos, sl_ticks, sl_retries = None, 0, 0
        wins, losses = 0, 0
        last_ma_fetch, btc, ma9, ma_slope, range_15m, feed_src = 0.0, None, None, 0.0, 0.0, "CB"
        prev_btc_price, last_btc_delta = None, 0.0
        last_tick_ts = time.time()

        while self.running:
            try:
                self.update_status(f"Mode: {'PAPER' if self.dry_run else 'LIVE'} | Bank: ${bank:.2f} ({bank-session_start_bank:+.2f}) | W:{wins} L:{losses}")
                slug, w_start, sec_left, md = self.get_market(client)
                if not slug or not md:
                    self.log("Waiting for active Polymarket US 5m market...")
                    time.sleep(1.5)
                    continue

                if pos and pos["w"] != w_start:
                    time.sleep(2.0)
                    if self.dry_run:
                        won = False
                        try:
                            sv = float(client.markets.settlement(pos["slug"]).get("settlement", 0))
                            won = (pos["side"] == "Up" and sv >= 0.5) or (pos["side"] == "Down" and sv < 0.5)
                        except Exception:
                            won = False
                        new_bank = round(bank + (pos["shares"] if won else 0.0), 2)
                    else:
                        new_bank = self.fetch_live_balance(client, bank)
                    realized_pnl = round(new_bank - pos["pre_trade_bank"], 2)
                    bank = new_bank
                    if realized_pnl >= 0:
                        wins += 1
                    else:
                        losses += 1
                    self.log(f"[SETTLED] PnL: ${realized_pnl:+.2f} | Bank: ${bank:.2f}")
                    self.log_trade_csv(pos["tier"], pos["side"], pos["entry"], 1.0 if realized_pnl >= 0 else 0.0, int(time.time() - pos["entry_time"]), "SETTLE", realized_pnl, bank, pos.get("btc", 0), pos.get("ma_gap", 0), pos.get("slope", 0), pos.get("rng", 0), pos.get("src", "CB"))
                    pos, sl_ticks, sl_retries = None, 0, 0

                if USE_9MA_FILTER and (time.time() - last_ma_fetch >= 4.0):
                    btc, ma9, ma_slope, range_15m, feed_src = self.get_btc_trend_and_range()
                    last_ma_fetch = time.time()
                    if btc is not None:
                        last_btc_delta = (btc - prev_btc_price) if prev_btc_price is not None else 0.0
                        prev_btc_price = btc

                up_bid = float((md.get("bestBid") or {}).get("value", 0) or 0)
                up_ask = float((md.get("bestAsk") or {}).get("value", 0) or 0)
                quotes = {
                    "Up": {"ask": up_ask, "bid": up_bid},
                    "Down": {"ask": round(1.0 - up_bid, 4) if up_bid > 0 else 0.0, "bid": round(1.0 - up_ask, 4) if up_ask > 0 else 0.0},
                }

                if pos:
                    now_ts = time.time()
                    freeze_sec = now_ts - last_tick_ts
                    last_tick_ts = now_ts

                    bid = quotes[pos["side"]]["bid"]
                    hold_sec = int(now_ts - pos["entry_time"])
                    shares = pos["shares"]
                    cost_usd = pos["cost_usd"]
                    live_pnl = round((bid - pos["entry"]) * shares, 2)
                    pnl_pct = (live_pnl / max(cost_usd, 0.01)) * 100
                    trail_pct = 0.12 if pnl_pct >= 18.0 else 0.25
                    trail_cents = (cost_usd * trail_pct) / max(shares, 0.01)

                    stage = "EARLY" if sec_left > EARLY_ENTRY_SEC else ("MID" if sec_left > MID_ENTRY_SEC else "EARLY-LATE")
                    if not pos.get("shadow_init"):
                        pos["shadow_init"] = True
                        pos["sl"] = max(round(pos["entry"] - trail_cents, 3), 0.01)

                    trailed_sl = max(round(bid - trail_cents, 3), 0.01)
                    if pnl_pct >= 18.0:
                        pos["j50_locked"] = True
                        locked_floor_p = round(pos["entry"] + ((cost_usd * 0.10) / max(shares, 0.01)), 3)
                        pos["j50_floor_p"] = locked_floor_p
                        profit_floor_sl = round(locked_floor_p + SELL_FILL_BUFFER, 3)
                        runner_cushion = 0.035 if bid >= 0.78 else 0.022
                        safe_cap_sl = max(round(bid - runner_cushion, 3), 0.01)
                        trailed_sl = max(trailed_sl, min(profit_floor_sl, safe_cap_sl))
                    if trailed_sl > pos["sl"]:
                        pos["sl"] = trailed_sl
                        pos["trailed"] = True

                    if stage == "EARLY-LATE":
                        if live_pnl > 0.0:
                            tp = round(bid - 0.01, 3)
                        else:
                            pos["sl"] = round(bid + 0.05, 3)
                            tp = max(pos["tp_runner"], round(pos["entry"] + 0.06, 2))
                    else:
                        tp = max(pos["tp_runner"], round(pos["entry"] + 0.06, 2))

                    self.log(f"[{sec_left}s | {stage}] {pos['side']} Bid:{bid*100:.1f}c SL:{pos['sl']*100:.1f}c P/NL:{live_pnl:+.2f}")

                    hit_tp = bid >= tp
                    hit_time_stop = (hold_sec >= MAX_HOLD_SEC) and (bid >= TIME_STOP_MIN_BID)
                    hit_freeze = (freeze_sec >= MAX_API_FREEZE_SEC) and (0 < bid <= (pos["sl"] + 0.04))

                    if hit_tp or hit_time_stop or hit_freeze or (0 < bid <= pos["sl"]):
                        extra_drop = sl_retries * SL_ESCALATION_STEP
                        raw_exec = max(0.02, round(bid - SELL_FILL_BUFFER - extra_drop, 3))
                        emerg_crash = (bid < (pos["entry"] - 0.06))
                        if pos.get("j50_locked") and (not emerg_crash) and sl_retries == 0:
                            exec_p = max(raw_exec, pos.get("j50_floor_p", pos["entry"] + 0.01))
                        else:
                            exec_p = raw_exec
                        cur_cash = bank if self.dry_run else self.fetch_live_balance(client, bank)
                        sold_ok, proceeds = self.place_sell(client, pos["slug"], pos["side"], shares, exec_p, cur_cash)
                        if sold_ok:
                            time.sleep(0.8)
                            new_bank = round(cur_cash + proceeds, 2) if self.dry_run else self.fetch_live_balance(client, cur_cash)
                            realized_pnl = round(new_bank - pos["pre_trade_bank"], 2)
                            bank = new_bank
                            if realized_pnl >= 0:
                                wins += 1
                            else:
                                losses += 1
                            reason = "TP" if hit_tp else ("TIME-STOP" if hit_time_stop else ("FREEZE" if hit_freeze else "SL_EXIT"))
                            self.log(f"[{reason}] Net PnL: ${realized_pnl:+.2f} | Bank: ${bank:.2f}")
                            self.log_trade_csv(pos["tier"], pos["side"], pos["entry"], exec_p, hold_sec, reason, realized_pnl, bank, pos.get("btc", 0), pos.get("ma_gap", 0), pos.get("slope", 0), pos.get("rng", 0), pos.get("src", feed_src))
                            pos, sl_ticks, sl_retries = None, 0, 0
                        else:
                            sl_retries += 1
                    else:
                        time.sleep(0.35)
                        continue

                if not self.dry_run:
                    bank = self.fetch_live_balance(client, bank)

                feed_offline = bool(USE_9MA_FILTER and btc is None)
                tier, min_buy, max_buy, tier_sl, tier_panic, tier_tp_runner = self.get_dynamic_entry_band(sec_left)
                ma_str = f"BTC:${btc:,.0f} Slp:{ma_slope:+.0f}" if btc else "9MA:N/A"
                self.log(f"[{sec_left}s | {tier or 'WAIT'}] {ma_str} | Up:{quotes['Up']['ask']*100:.1f}c Dn:{quotes['Down']['ask']*100:.1f}c")

                if tier and (not feed_offline) and (w_start not in attempted_windows) and ((quotes["Up"]["ask"] + quotes["Down"]["ask"]) <= 1.04):
                    for side in ("Up", "Down"):
                        ask = quotes[side]["ask"]
                        bid = quotes[side]["bid"]
                        if (ask - bid) > 0.04:
                            continue
                        if min_buy <= ask <= max_buy:
                            if USE_9MA_FILTER and btc:
                                if abs(range_15m) > 1000.0 or abs(last_btc_delta) > 250.0:
                                    continue
                                ma_gap = btc - ma9
                                if side == "Up" and (ma_gap < MA_DIFF_MIN or ma_slope < MIN_MA_SLOPE):
                                    continue
                                if side == "Down" and ((-ma_gap) < MA_DIFF_MIN or ma_slope > -MIN_MA_SLOPE):
                                    continue
                            safe_bet = self.compute_safe_bet_size(bank)
                            if safe_bet <= 0:
                                break
                            attempted_windows.add(w_start)
                            pre_trade_bank = bank
                            buy_limit = min(max_buy, round(ask + BUY_FILL_BUFFER, 3))
                            shares = round(safe_bet / buy_limit, 2)
                            filled_sh, fill_p, actual_cost = self.place_buy(client, slug, side, shares, buy_limit, ask, pre_trade_bank)
                            if filled_sh > 0:
                                bank = round(bank - actual_cost, 2) if self.dry_run else self.fetch_live_balance(client, round(bank - actual_cost, 2))
                                last_tick_ts = time.time()
                                pos = {
                                    "slug": slug, "w": w_start, "tier": tier, "side": side,
                                    "shares": filled_sh, "entry": fill_p, "cost_usd": actual_cost,
                                    "btc": btc or 0, "ma_gap": (btc - ma9) if (btc and ma9) else 0,
                                    "slope": ma_slope, "rng": range_15m, "src": feed_src,
                                    "sl": max(tier_sl, round(fill_p - MAX_SL_DROP, 3)),
                                    "tp_runner": tier_tp_runner, "entry_time": time.time(),
                                    "trailed": False, "pre_trade_bank": pre_trade_bank,
                                }
                                break
            except Exception as e:
                self.log(f"Error: {e}")
            time.sleep(1.0)
        self.log("[STOPPED] Jeffery V12 is offline.")

if __name__ == "__main__":
    JefferyAndroidApp().run()

