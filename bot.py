"""
نظام التداول الآلي والشامل V2 + Live Interactive UI
يجمع بين: Auto Trading Engine, Risk Manager V2, News Filter, SQLite DB, والواجهة التفاعلية المباشرة
"""

import asyncio
import logging
import os
import re
import sqlite3
import time
import threading
import signal
from datetime import datetime, timedelta
from typing import Optional, List, Tuple, Dict
from enum import Enum
from functools import wraps

import requests
import numpy as np
import MetaTrader5 as mt5
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters,
)

# ═══════════════════════════════════════════════════════════════
# 1. إعدادات التسجيل والبيئة
# ═══════════════════════════════════════════════════════════════

def load_environment_file() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for filename in (".env", "env"):
        env_path = os.path.join(base_dir, filename)
        if not os.path.exists(env_path):
            continue

        with open(env_path, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)

load_environment_file()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("trading_bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "812917116:AAHVqZ4SWltVXBQ9jEVuNM2X00wX__pstm8")
AUTHORIZED_USERS = set()
auth_env = os.getenv("AUTHORIZED_USERS", "")
if auth_env:
    AUTHORIZED_USERS = {int(x.strip()) for x in auth_env.split(",")}

BOT_MAGIC = 100000
BOT_MAGIC_ZONE = 100001
BOT_MAGIC_DIRECT = 100002
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"
DB_PATH = os.getenv("DB_PATH", "trades.db")

ZONE_LEVELS = int(os.getenv("ZONE_LEVELS", "4"))
ZONE_STEP_POINTS = int(os.getenv("ZONE_STEP_POINTS", "150"))
ZONE_SL_PIPS = float(os.getenv("ZONE_SL_PIPS", "200"))
ZONE_TP_PIPS = float(os.getenv("ZONE_TP_PIPS", "100"))

_db_lock = threading.Lock()


# ═══════════════════════════════════════════════════════════════
# 2. الهياكل الوهمية للوحدات المكملة
# ═══════════════════════════════════════════════════════════════
try:
    from strategies_v2 import StrategyEngine, Signal, StrategyType, SessionFilter
except ImportError:
    class Signal:
        def __init__(self, symbol, direction, entry_price, sl_price, tp_price, lot_size=0.01, confidence=0.7, strategy=None, reason=""):
            self.symbol = symbol
            self.direction = direction
            self.entry_price = entry_price
            self.sl_price = sl_price
            self.tp_price = tp_price
            self.lot_size = lot_size
            self.confidence = confidence
            self.strategy = strategy or type('obj', (object,), {'value': 'Zone/Direct Strategy'})
            self.reason = reason

    class SessionFilter:
        @staticmethod
        def get_current_session():
            return "Active Market Session"

    class StrategyEngine:
        def __init__(self, symbols):
            self.symbols = symbols
        def get_best_signal(self):
            return None

try:
    from performance_tracker import (
        init_performance_tables, log_trade_performance, 
        get_performance_report, log_equity_snapshot,
        get_kelly_stats
    )
except ImportError:
    def init_performance_tables(): pass
    def log_trade_performance(*args, **kwargs): pass
    def get_performance_report(): return "📊 تقرير الأداء غير متاح حالياً."
    def log_equity_snapshot(balance, equity): pass
    def get_kelly_stats(strategy=None, lookback=200): return 0.04, 0.55, 1.5


# ═══════════════════════════════════════════════════════════════
# 3. إدارة الأخبار الاقتصادية (News Filter)
# ═══════════════════════════════════════════════════════════════
HIGH_IMPACT_EVENTS = ["Non-Farm Payrolls", "NFP", "Interest Rate", "CPI", "GDP", "FOMC"]
CURRENCY_PAIRS = {
    "USD": ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "USDJPY", "XAUUSD"],
    "EUR": ["EURUSD", "EURGBP", "EURJPY"],
    "GBP": ["GBPUSD", "EURGBP", "GBPJPY"],
    "XAU": ["XAUUSD"]
}

class NewsFilter:
    def __init__(self):
        self.buffer_minutes = int(os.getenv("NEWS_BUFFER_MINUTES", "30"))
        self.last_check = datetime.min
        self.cached_events: List[dict] = []

    def fetch_forexfactory((self)) -> List[dict]:
        try:
            url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
            res = requests.get(url, timeout=10)
            if res.status_code == 200:
                return [e for e in res.json() if e.get("impact", "").lower() == "high"]
        except Exception as e:
            logger.warning(f"⚠️ تعذر جلب الأخبار: {e}")
        return []

    def is_news_time(self, symbol: str) -> Tuple[bool, str]:
        if datetime.now() - self.last_check > timedelta(minutes=15):
            self.cached_events = self.fetch_forexfactory()
            self.last_check = datetime.now()

        currencies = [c for c, pairs in CURRENCY_PAIRS.items() if symbol in pairs]
        for event in self.cached_events:
            if event.get("country") in currencies:
                try:
                    event_time = datetime.strptime(event["date"], "%Y-%m-%dT%H:%M:%S")
                    if abs((event_time - datetime.now()).total_seconds()) / 60 <= self.buffer_minutes:
                        return True, f"📰 خبر هائل: {event.get('title')} ({event.get('country')})"
                except:
                    continue
        return False, ""

_news_filter = NewsFilter()

# ═══════════════════════════════════════════════════════════════
# 4. إدارة المخاطر V2 (Risk Manager)
# ═══════════════════════════════════════════════════════════════
class RiskMode(Enum):
    FIXED = "fixed"
    KELLY = "kelly"
    HALF_KELLY = "half_kelly"

class RiskManagerV2:
    def __init__(self):
        self.max_daily_loss_percent = float(os.getenv("MAX_DAILY_LOSS_PERCENT", "5"))
        self.max_drawdown_percent = float(os.getenv("MAX_DRAWDOWN_PERCENT", "10"))

    def get_account_stats(self) -> Dict:
        acc = mt5.account_info()
        if not acc: return {}
        return {"balance": acc.balance, "equity": acc.equity, "margin_free": acc.margin_free, "profit": acc.profit}

    def can_trade(self) -> Tuple[bool, str]:
        acc = mt5.account_info()
        if not acc: return False, "❌ MT5 غير متصل"
        if acc.margin_level != 0 and acc.margin_level < 200:
            return False, f"🛑 الهامش منخفض جداً ({acc.margin_level:.2f}%)"
        return True, "✅ جميع الفحوصات آمنة"

    def get_risk_report(self) -> str:
        stats = self.get_account_stats()
        if not stats: return "❌ تعذر جلب البيانات"
        return (
            f"🛡️ *تقرير المخاطر والحساب*\n"
            f"💵 الرصيد: `{stats['balance']:.2f}` | 💎 السيولة: `{stats['equity']:.2f}`\n"
            f"📈 الربح العائم: `{stats['profit']:.2f}` | 🛡️ الهامش الحر: `{stats['margin_free']:.2f}`"
        )

# ═══════════════════════════════════════════════════════════════
# 5. قاعدة البيانات والربط مع MT5
# ═══════════════════════════════════════════════════════════════
def db_operation(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        with _db_lock:
            return func(*args, **kwargs)
    return wrapper

def init_mt5():
    if not mt5.initialize():
        logger.error(f"❌ فشل الاتصال بـ MetaTrader 5: {mt5.last_error()}")
        return False
    logger.info("✅ تم الاتصال بـ MetaTrader 5 بنجاح!")
    return True

def get_filling_mode(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if not symbol_info: return mt5.ORDER_FILLING_IOC
    filling = symbol_info.filling_mode
    if filling & mt5.SYMBOL_FILLING_FOK: return mt5.ORDER_FILLING_FOK
    elif filling & mt5.SYMBOL_FILLING_IOC: return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_RETURN

# ═══════════════════════════════════════════════════════════════
# 6. محرك تنفيذ الاستراتيجيات (Zone & Direct Deals)
# ═══════════════════════════════════════════════════════════════
def execute_zone_trade(symbol, direction, total_lot, levels=ZONE_LEVELS, step_points=ZONE_STEP_POINTS):
    if not mt5.symbol_select(symbol, True):
        return False, f"الزوج {symbol} غير مفعل."

    tick = mt5.symbol_info_tick(symbol)
    symbol_info = mt5.symbol_info(symbol)
    if not tick or not symbol_info:
        return False, f"تعذر جلب أسعار {symbol}."

    point = symbol_info.point
    lot_per_level = max(round(total_lot / levels, 2), symbol_info.volume_min)
    base_price = tick.bid if direction == "SELL" else tick.ask
    results = []

    for i in range(levels):
        if direction == "SELL":
            price = base_price + (i * step_points * point)
            order_type = mt5.ORDER_TYPE_SELL if i == 0 else mt5.ORDER_TYPE_SELL_LIMIT
        else:
            price = base_price - (i * step_points * point)
            order_type = mt5.ORDER_TYPE_BUY if i == 0 else mt5.ORDER_TYPE_BUY_LIMIT

        action_type = mt5.TRADE_ACTION_DEAL if i == 0 else mt5.TRADE_ACTION_PENDING

        request = {
            "action": action_type,
            "symbol": symbol,
            "volume": lot_per_level,
            "type": order_type,
            "price": round(price, symbol_info.digits),
            "deviation": 20,
            "magic": BOT_MAGIC_ZONE,
            "comment": f"Zone L{i+1}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": get_filling_mode(symbol),
        }

        result = mt5.order_send(request)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            results.append(f"🟢 مستوى {i+1}: @ {round(price, symbol_info.digits)} (أمر: #{result.order})")
        else:
            err = result.comment if result else str(mt5.last_error())
            results.append(f"🔴 مستوى {i+1}: فشل ({err})")

    return True, "\n".join(results)

def set_breakeven_all():
    positions = mt5.positions_get()
    if not positions: return "لا توجد صفقات مفتوحة لتأمينها."
    count = 0
    for pos in positions:
        req = {"action": mt5.TRADE_ACTION_SLTP, "position": pos.ticket, "sl": pos.price_open, "tp": pos.tp}
        res = mt5.order_send(req)
        if res and res.retcode == mt5.TRADE_RETCODE_DONE: count += 1
    return f"🛡️ تم نقل الستوب لنقطة الدخول لـ {count} صفقة."

# ═══════════════════════════════════════════════════════════════
# 7. وظيفة المتابعة الحية التلقائية (Live Updating Task)
# ═══════════════════════════════════════════════════════════════
async def monitor_positions_task(chat_id: int, message_id: int, context: ContextTypes.DEFAULT_TYPE):
    """تحديث الرسالة ذاتها تلقائياً كل 3 ثوانٍ بطريقة تفاعلية طالما توجد صفقات مفتوحة."""
    last_text = ""
    while True:
        positions = mt5.positions_get()

        if not positions:
            final_msg = "✅ **تم إغلاق كافة الصفقات.**\nلا توجد صفقات نشطة حالياً."
            if last_text != final_msg:
                try:
                    await context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=final_msg)
                except Exception:
                    pass
            break

        acc = mt5.account_info()
        if acc:
            profit_icon = "🟢" if acc.profit >= 0 else "🔴"
            msg = (
                f"🔄 **متابعة مباشرة وحية (Live Monitor):**\n\n"
                f"📦 صفقات مفتوحة: `{len(positions)}`\n"
                f"💰 الرصيد (Balance): `{acc.balance:.2f}`\n"
                f"📈 السيولة (Equity): `{acc.equity:.2f}`\n"
                f"🛡️ الهامش الحر: `{acc.margin_free:.2f}`\n"
                f"{profit_icon} الربح العائم: `{acc.profit:.2f}$`"
            )

            if msg != last_text:
                try:
                    await context.bot.edit_message_text(
                        chat_id=chat_id, message_id=message_id, text=msg, parse_mode="Markdown"
                    )
                    last_text = msg
                except Exception:
                    pass

        await asyncio.sleep(3)

# ═══════════════════════════════════════════════════════════════
# 8. الواجهة التفاعلية والأزرار الملونة
# ═══════════════════════════════════════════════════════════════
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [
            InlineKeyboardButton("🟢 شراء منطقة EURUSD", callback_data="z_buy_eur"),
            InlineKeyboardButton("🔴 بيع منطقة EURUSD", callback_data="z_sell_eur"),
        ],
        [
            InlineKeyboardButton("🟡 شراء منطقة الذهب", callback_data="z_buy_gold"),
            InlineKeyboardButton("🟠 بيع منطقة الذهب", callback_data="z_sell_gold"),
        ],
        [
            InlineKeyboardButton("🔵 حالة الحساب المباشرة", callback_data="account_status"),
            InlineKeyboardButton("🛡️ تأمين الصفقات (BreakEven)", callback_data="breakeven_all"),
        ],
        [
            InlineKeyboardButton("⛔ إغلاق جميع الصفقات", callback_data="close_all"),
            InlineKeyboardButton("🧹 إلغاء المعلق", callback_data="cancel_pending"),
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    msg = "🎛️ **لوحة التحكم المدمجة V2 (الأوامر المباشرة والاستراتيجيات):**"
    if update.message:
        await update.message.reply_text(msg, reply_markup=reply_markup, parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.message.reply_text(msg, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = query.message.chat_id

    if data in ["z_buy_eur", "z_sell_eur", "z_buy_gold", "z_sell_gold"]:
        symbol = "EURUSD" if "eur" in data else "XAUUSD"
        direction = "BUY" if "buy" in data else "SELL"
        
        await query.message.reply_text(f"⏳ جاري تنفيذ استراتيجية المنطقة ({symbol} {direction})...")
        _, msg = execute_zone_trade(symbol, direction, 0.04)
        status_msg = await query.message.reply_text(f"🎯 التقرير:\n\n{msg}")

        # تفعيل وظيفة التحديث الحي المباشر في خلفية البرنامج
        asyncio.create_task(monitor_positions_task(chat_id, status_msg.message_id, context))

    elif data == "breakeven_all":
        res_msg = set_breakeven_all()
        await query.message.reply_text(res_msg)

    elif data == "account_status":
        acc = mt5.account_info()
        if acc:
            msg = (
                f"📊 **حالة الحساب:**\nالرصيد: `{acc.balance:.2f}`\nالسيولة: `{acc.equity:.2f}`\n"
                f"الهامش الحر: `{acc.margin_free:.2f}`\nالربح العائم: `{acc.profit:.2f}`"
            )
            status_msg = await query.message.reply_text(msg, parse_mode="Markdown")
            if mt5.positions_get():
                asyncio.create_task(monitor_positions_task(chat_id, status_msg.message_id, context))

    elif data == "close_all":
        positions = mt5.positions_get()
        if not positions:
            await query.message.reply_text("لا توجد صفقات مفتوحة.")
            return
        count = 0
        for pos in positions:
            order_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
            tick = mt5.symbol_info_tick(pos.symbol)
            price = tick.bid if order_type == mt5.ORDER_TYPE_SELL else tick.ask
            req = {
                "action": mt5.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": pos.volume,
                "type": order_type, "position": pos.ticket, "price": price,
                "type_filling": get_filling_mode(pos.symbol),
            }
            res = mt5.order_send(req)
            if res and res.retcode == mt5.TRADE_RETCODE_DONE: count += 1
        await query.message.reply_text(f"🛑 تم إغلاق {count} صفقة بنجاح.")

    elif data == "cancel_pending":
        orders = mt5.orders_get()
        if not orders:
            await query.message.reply_text("لا توجد أوامر معلقة.")
            return
        count = 0
        for order in orders:
            req = {"action": mt5.TRADE_ACTION_REMOVE, "order": order.ticket}
            res = mt5.order_send(req)
            if res and res.retcode == mt5.TRADE_RETCODE_DONE: count += 1
        await query.message.reply_text(f"🧹 تم إلغاء {count} أمر معلق.")

# ═══════════════════════════════════════════════════════════════
# 9. نقطة التشغيل الرئيسية (Main)
# ═══════════════════════════════════════════════════════════════
if __name__ == '__main__':
    if init_mt5():
        app = ApplicationBuilder().token(TOKEN).build()

        app.add_handler(CommandHandler("start", start))
        app.add_handler(CallbackQueryHandler(button_handler))

        print("🚀 تم تشغيل البوت المدمج الشامل (V2 Engine + Live Interactive UI)...")
        app.run_polling()
    else:
        logger.critical("❌ تعذر التشغيل بدون MetaTrader 5.")
