worker: python bot.py"""
🤖 بوت التداول الشامل متعدد المستخدمين (Multi-User Engine V3)
تطوير: MetaApi Integration + Dynamic Lot Sizing + Technical Filters + Live UI
يتيح لكل مستخدم ربط حسابه والتداول عليه بشكل منفصل تماماً.
"""

import os
import sqlite3
import asyncio
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Tuple, Dict

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters, ConversationHandler
)
from metaapi_cloud_sdk import MetaApi

# ═══════════════════════════════════════════════════════════════
# 1. الإعدادات العامة والمتغيرات
# ═══════════════════════════════════════════════════════════════
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler("multi_bot.log", encoding="utf-8"), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# سحب توكين تليجرام من متغيرات البيئة لحمايته
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "812917116:AAHVqZ4SWltVXBQ9jEVuNM2X00wX__pstm8")

# وضع توكين MetaApi الخاص بك مباشرة
META_API_TOKEN = os.getenv(
    "META_API_TOKEN", 
    "eyJhbGciOiJSUzUxMiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiIwNzhkODhkNGZmOTNmZjA3NzRjMWFhOWQwNTBmMzM0OSIsImFjY2Vzc1J1bGVzIjpbeyJpZCI6InRyYWRpbmctYWNjb3VudC1tYW5hZ2VtZW50LWFwaSIsIm1ldGhvZHMiOlsidHJhZGluZy1hY2NvdW50LW1hbmFnZW1lbnQtYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcmVzdC1hcGkiLCJtZXRob2RzIjpbIm1ldGFhcGktYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcnBjLWFwaSIsIm1ldGhvZHMiOlsibWV0YWFwaS1hcGk6d3M6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcmVhbC10aW1lLXN0cmVhbWluZy1hcGkiLCJtZXRob2RzIjpbIm1ldGFhcGktYXBpOndzOnB1YmxpYzoqOioiXSwicm9sZXMiOlsicmVhZGVyIiwid3JpdGVyIl0sInJlc291cmNlcyI6WyIqOiRVU0VSX0lEJDoqIl19LHsiaWQiOiJtZXRhc3RhdHMtYXBpIiwibWV0aG9kcyI6WyJtZXRhc3RhdHMtYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6InJpc2stbWFuYWdlbWVudC1hcGkiLCJtZXRob2RzIjpbInJpc2stbWFuYWdlbWVudC1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciIsIndyaXRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfSx7ImlkIjoiY29weWZhY3RvcnktYXBpIiwibWV0aG9kcyI6WyJjb3B5ZmFjdG9yeS1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciIsIndyaXRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfSx7ImlkIjoibXQtbWFuYWdlci1hcGkiLCJtZXRob2RzIjpbIm10LW1hbmFnZXItYXBpOnJlc3Q6ZGVhbGluZzoqOioiLCJtdC1tYW5hZ2VtZW50LWFwaTpyZXN0OnB1YmxpYzoqOioiXSwicm9sZXMiOlsicmVhZGVyIiwid3JpdGVyIl0sInJlc291cmNlcyI6WyIqOiRVU0VSX0lEJDoqIl19LHsiaWQiOiJiaWxsaW5nLWFwaSIsIm1ldGhvZHMiOlsiYmlsbGluZy1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfV0sImlnbm9yZVJhdGVMaW1pdHMiOmZhbHNlLCJ0b2tlbklkIjoiMjAyMTAyMTMiLCJpbXBlcnNvbmF0ZWQiOmZhbHNlLCJyZWFsVXNlcklkIjoiMDc4ZDg4ZDRmZjkzZmYwNzc0YzFhYTlkMDUwZjMzNDkiLCJpYXQiOjE3ODY1ODAxNTgsImV4cCI6MTc5NDM1NjE1OH0.lBsEtKuKQHrfzy8X30wK9AZmjViUfgmEah9f7Ve5xMDdMMnQXmDxkfSknhBug6VBIh1ALBu92BZvAZ1p4mu0-D2-rIo66-UXh6-IpfKaGqDERLr1wmA8gwFrvT7bYFk190pwc3hIAAm2gif8K48yKYlALNB28NVJ6a5V9ArVZKHLMN6XXtWRay3dIIfHbWZfCVdvHKWrbjdZimoKw3IdV2UKEfvbD5m8oeNZqLYqT7A_O8O75ZwkBTDucoLufSiCOws47RxaCgVL0iS95yyRnTd8SivzFhOnlosh820S5y3DgQMOgHFLSBN6Q16waaue1UTRU4iRvwAfotSCJRI4nTMh8b59ScIIAZOYXImJSGfziouDr9vYqFtv4Al8x27kSdS8-j_HCTAN9htvgTjt3X-TqTyFRA1VbpeqnHdd_kk7lx0wXsz3WKF9Nnv1eSDq3MmNeyaTxVrvJJGY5pZ-gjUYApXvrp70ice3uwH9fRxx-9iT2SZFusuoen7vSXK_IHvTeKje8AzX9fjsGoBWg-3bF7zOaoQ-CDBITPHSG4iiA_4oqvqpXZzMaIECFPcuKCQiKkPDRFdnmWb7PXauZHnh8YiEwws3W3kLIjM6KfPGJJJ07cVl6Qv44WWe54U3F89SCj4VW_f52oW1czkl0Zp894rkt1dNP666ooa9jVs"
)

# تهيئة MetaApi
api = MetaApi(token=META_API_TOKEN)

# حالات محادثة ربط الحساب
LOGIN, PASSWORD, SERVER = range(3)

# ═══════════════════════════════════════════════════════════════
# 2. قاعدة البيانات المحلية لحفظ ربط الحسابات
# ═══════════════════════════════════════════════════════════════
def init_db():
    conn = sqlite3.connect("users_accounts.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_accounts (
            user_id INTEGER PRIMARY KEY,
            account_id TEXT,
            login TEXT,
            server TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

def get_user_account_id(user_id: int) -> str:
    conn = sqlite3.connect("users_accounts.db")
    cursor = conn.cursor()
    cursor.execute("SELECT account_id FROM user_accounts WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

# ═══════════════════════════════════════════════════════════════
# 3. الفلاتر الفنية وإدارة المخاطر (Technical & Risk)
# ═══════════════════════════════════════════════════════════════
class TechnicalFilter:
    @staticmethod
    async def check_indicators(connection, symbol: str, direction: str) -> Tuple[bool, str]:
        try:
            candles = await connection.get_historical_candles(symbol, '15m', datetime.now() - timedelta(days=2), 100)
            if not candles or len(candles) < 50:
                return True, "⚠️ بيانات غير كافية للتحليل الفني، التداول معتمد على الحركة المباشرة."
            
            close_prices = [c['close'] for c in candles]
            ema50 = np.mean(close_prices[-50:])
            current_price = close_prices[-1]

            if direction == "BUY" and current_price < ema50:
                return False, f"🛑 السعر أسفل EMA50 ({current_price:.5f} < {ema50:.5f}). مسار هابط."
            elif direction == "SELL" and current_price > ema50:
                return False, f"🛑 السعر أعلى EMA50 ({current_price:.5f} > {ema50:.5f}). مسار صاعد."

            return True, "✅ الاتجاه الفني متوافق مع الصفقة."
        except Exception as e:
            return True, f"⚠️ متعذر جلب الفلاتر الفنية: {e}"

# ═══════════════════════════════════════════════════════════════
# 4. محرك تنفيذ الصفقات عبر MetaApi
# ═══════════════════════════════════════════════════════════════
async def execute_trade_for_user(user_id: int, symbol: str, action_type: str, lot_size=0.01) -> Tuple[bool, str]:
    account_id = get_user_account_id(user_id)
    if not account_id:
        return False, "❌ لم تقم بربط حسابك بعد. اضغط على /start للربط."

    try:
        account = await api.metatrader_account_api.get_account(account_id)
        connection = account.get_rpc_connection()
        await connection.connect()
        await connection.wait_synchronized()

        # الفحص الفني قبل التنفيذ
        is_ok, tech_msg = await TechnicalFilter.check_indicators(connection, symbol, action_type)
        if not is_ok:
            return False, tech_msg

        # تنفيذ الصفقة بناءً على طلب المستخدم
        if action_type == "BUY":
            result = await connection.create_market_buy_order(symbol, lot_size, 0, 0, {"comment": "MetaApi AutoBot"})
        else:
            result = await connection.create_market_sell_order(symbol, lot_size, 0, 0, {"comment": "MetaApi AutoBot"})

        return True, f"🟢 تم تنفيذ صفقة {action_type} بنجاح على حسابك الشخصي!\nرقم الصفقة: `{result['numericCode']}`\n{tech_msg}"

    except Exception as e:
        logger.error(f"خطأ في التنفيذ للمستخدم {user_id}: {e}")
        return False, f"🔴 فشل تنفيذ الصفقة: {e}"

# ═══════════════════════════════════════════════════════════════
# 5. المتابعة الحية التلقائية لحساب المستخدم
# ═══════════════════════════════════════════════════════════════
async def monitor_user_positions_task(chat_id: int, user_id: int, message_id: int, context: ContextTypes.DEFAULT_TYPE):
    account_id = get_user_account_id(user_id)
    if not account_id: return

    try:
        account = await api.metatrader_account_api.get_account(account_id)
        connection = account.get_rpc_connection()
        await connection.connect()
        await connection.wait_synchronized()

        last_text = ""
        while True:
            positions = await connection.get_positions()
            account_info = await connection.get_account_information()

            if not positions:
                final_msg = "✅ **لا توجد صفقات مفتوحة على حسابك حالياً.**"
                if last_text != final_msg:
                    try: await context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=final_msg)
                    except Exception: pass
                break

            profit_icon = "🟢" if account_info['profit'] >= 0 else "🔴"
            msg = (
                f"🔄 **متابعة مباشرة لحسابك الشخصي (Live Monitor):**\n\n"
                f"📦 صفقاتك النشطة: `{len(positions)}`\n"
                f"💰 الرصيد: `{account_info['balance']:.2f}$`\n"
                f"💎 السيولة: `{account_info['equity']:.2f}$`\n"
                f"{profit_icon} الربح العائم الحكيم: `{account_info['profit']:.2f}$`"
            )

            if msg != last_text:
                try:
                    await context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=msg, parse_mode="Markdown")
                    last_text = msg
                except Exception: pass

            await asyncio.sleep(4)
    except Exception as e:
        logger.error(f"خطأ في المتابعة الحية للمستخدم {user_id}: {e}")

# ═══════════════════════════════════════════════════════════════
# 6. واجهة التفاعل والأوامر بـ Telegram
# ═══════════════════════════════════════════════════════════════
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    account_id = get_user_account_id(user_id)

    if account_id:
        keyboard = [
            [InlineKeyboardButton("🟢 شراء EURUSD", callback_data="buy_eur"), InlineKeyboardButton("🔴 بيع EURUSD", callback_data="sell_eur")],
            [InlineKeyboardButton("🟡 شراء الذهب", callback_data="buy_gold"), InlineKeyboardButton("🟠 بيع الذهب", callback_data="sell_gold")],
            [InlineKeyboardButton("📊 حالة حسابي المباشرة", callback_data="my_account"), InlineKeyboardButton("⚙️ إعادة ربط حساب", callback_data="reconnect")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        msg = "👋 **أهلاً بك في لوحة تحكم حسابك الشخصي!**\nيمكنك البدء بالتداول الآن مباشرة:"
        
        if update.message: await update.message.reply_text(msg, reply_markup=reply_markup, parse_mode="Markdown")
        elif update.callback_query: await update.callback_query.message.reply_text(msg, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        keyboard = [[InlineKeyboardButton("🔗 ربط حساب MT5 جديد", callback_data="connect_acc")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "👋 أهلاً بك! هذا البوت متعدد الحسابات ويتيح لك التحكم بحسابك الشخصي فقط.\n"
            "اضغط على الزر لربط حسابك بـ MetaTrader 5 للبدء:",
            reply_markup=reply_markup
        )

# --- خطوات محادثة ربط الحساب (ConversationHandler) ---
async def start_connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.message.reply_text("أدخل **رقم حساب التداول (Account Login)**:")
    return LOGIN

async def get_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['login'] = update.message.text.strip()
    await update.message.reply_text("أدخل **كلمة مرور التداول (Password)**:")
    return PASSWORD

async def get_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['password'] = update.message.text.strip()
    await update.message.reply_text("أدخل **اسم السيرفر بالكامل (Server Name)**\nمثال: `Exness-Real10` أو `ICMarkets-Demo`:")
    return SERVER

async def get_server(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    server = update.message.text.strip()
    login = context.user_data['login']
    password = context.user_data['password']

    status_msg = await update.message.reply_text("⏳ جاري ربط حسابك بسيرفرات السحابة، يرجى الانتظار...")

    try:
        # إنشاء الحساب في السحابة
        account = await api.metatrader_account_api.create_account({
            'name': f'User_{user_id}',
            'type': 'cloud',
            'login': login,
            'password': password,
            'server': server,
            'platform': 'mt5',
            'application': 'MetaApi'
        })
        
        # حفظ الحساب لقاعدة البيانات
        conn = sqlite3.connect("users_accounts.db")
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO user_accounts VALUES (?, ?, ?, ?)", (user_id, account.id, login, server))
        conn.commit()
        conn.close()

        await status_msg.edit_text("✅ **تم ربط حسابك بنجاح!**\nيمكنك الآن التحكم به بحرية وإعطاء الأوامر.")
        await start(update, context)

    except Exception as e:
        await status_msg.edit_text(f"❌ تعذر ربط الحساب. تأكد من البيانات والإعدادات.\nالسبب: {e}")

    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("تم إلغاء عملية الربط.")
    return ConversationHandler.END

# --- معالجة الضغط على الأزرار ---
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = update.effective_user.id
    chat_id = query.message.chat_id

    if data in ["buy_eur", "sell_eur", "buy_gold", "sell_gold"]:
        symbol = "EURUSD" if "eur" in data else "XAUUSD"
        direction = "BUY" if "buy" in data else "SELL"

        await query.message.reply_text(f"⏳ جاري معالجة أمر {direction} لـ {symbol} على حسابك الشخصي...")
        success, msg = await execute_trade_for_user(user_id, symbol, direction)
        status_msg = await query.message.reply_text(msg, parse_mode="Markdown")

        if success:
            asyncio.create_task(monitor_user_positions_task(chat_id, user_id, status_msg.message_id, context))

    elif data == "my_account":
        account_id = get_user_account_id(user_id)
        if not account_id:
            await query.message.reply_text("❌ لم تقم بربط حسابك.")
            return

        try:
            account = await api.metatrader_account_api.get_account(account_id)
            connection = account.get_rpc_connection()
            await connection.connect()
            await connection.wait_synchronized()
            info = await connection.get_account_information()

            msg = (
                f"📊 **حالة حسابك الشخصي الحالية:**\n\n"
                f"💵 الرصيد (Balance): `{info['balance']:.2f}$`\n"
                f"💎 السيولة (Equity): `{info['equity']:.2f}$`\n"
                f"📈 الربح المباشر: `{info['profit']:.2f}$`"
            )
            status_msg = await query.message.reply_text(msg, parse_mode="Markdown")
            asyncio.create_task(monitor_user_positions_task(chat_id, user_id, status_msg.message_id, context))
        except Exception as e:
            await query.message.reply_text(f"❌ فشل جلب بيانات الحساب: {e}")

    elif data == "reconnect":
        keyboard = [[InlineKeyboardButton("🔗 ربط حساب جديد", callback_data="connect_acc")]]
        await query.message.reply_text("اضغط على الزر أدناه لتحديث بيانات الربط:", reply_markup=InlineKeyboardMarkup(keyboard))

# ═══════════════════════════════════════════════════════════════
# 7. تشغيل البوت
# ═══════════════════════════════════════════════════════════════
if __name__ == '__main__':
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    # محادثة التسجيل والربط
    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_connect, pattern="^connect_acc$")],
        states={
            LOGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_login)],
            PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_password)],
            SERVER: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_server)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(button_handler))

    print("🚀 تم تشغيل البوت متعدد المستخدمين (MetaApi Multi-User Engine V3)...")
    app.run_polling()
