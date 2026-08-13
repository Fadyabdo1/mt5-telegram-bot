# -*- coding: utf-8 -*-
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

# إعداد الـ Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler("multi_bot.log"), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# المتغيرات البيئية أو المفاتيح المباشرة
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "812917116:AAHVqZ4SWltVXBQ9jEVuNM2X00wX__pstm8")
META_API_TOKEN = os.getenv("META_API_TOKEN", "eyJhbGciOiJSUzUxMiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiIwNzhkODhkNGZmOTNmZjA3NzRjMWFhOWQwNTBmMzM0OSIsImFjY2Vzc1J1bGVzIjpbeyJpZCI6InRyYWRpbmctYWNjb3VudC1tYW5hZ2VtZW50LWFwaSIsIm1ldGhvZHMiOlsidHJhZGluZy1hY2NvdW50LW1hbmFnZW1lbnQtYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcmVzdC1hcGkiLCJtZXRob2RzIjpbIm1ldGFhcGktYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcnBjLWFwaSIsIm1ldGhvZHMiOlsibWV0YWFwaS1hcGk6d3M6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6Im1ldGFhcGktcmVhbC10aW1lLXN0cmVhbWluZy1hcGkiLCJtZXRob2RzIjpbIm1ldGFhcGktYXBpOndzOnB1YmxpYzoqOioiXSwicm9sZXMiOlsicmVhZGVyIiwid3JpdGVyIl0sInJlc291cmNlcyI6WyIqOiRVU0VSX0lEJDoqIl19LHsiaWQiOiJtZXRhc3RhdHMtYXBpIiwibWV0aG9kcyI6WyJtZXRhc3RhdHMtYXBpOnJlc3Q6cHVibGljOio6KiJdLCJyb2xlcyI6WyJyZWFkZXIiLCJ3cml0ZXIiXSwicmVzb3VyY2VzIjpbIio6JFVTRVJfSUQkOioiXX0seyJpZCI6InJpc2stbWFuYWdlbWVudC1hcGkiLCJtZXRob2RzIjpbInJpc2stbWFuYWdlbWVudC1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciIsIndyaXRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfSx7ImlkIjoiY29weWZhY3RvcnktYXBpIiwibWV0aG9kcyI6WyJjb3B5ZmFjdG9yeS1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciIsIndyaXRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfSx7ImlkIjoibXQtbWFuYWdlci1hcGkiLCJtZXRob2RzIjpbIm10LW1hbmFnZXItYXBpOnJlc3Q6ZGVhbGluZzoqOioiLCJtdC1tYW5hZ2VyLWFwaTpyZXN0OnB1YmxpYzoqOioiXSwicm9sZXMiOlsicmVhZGVyIiwid3JpdGVyIl0sInJlc291cmNlcyI6WyIqOiRVU0VSX0lEJDoqIl19LHsiaWQiOiJiaWxsaW5nLWFwaSIsIm1ldGhvZHMiOlsiYmlsbGluZy1hcGk6cmVzdDpwdWJsaWM6KjoqIl0sInJvbGVzIjpbInJlYWRlciJdLCJyZXNvdXJjZXMiOlsiKjokVVNFUl9JRCQ6KiJdfV0sImlnbm9yZVJhdGVMaW1pdHMiOmZhbHNlLCJ0b2tlbklkIjoiMjAyMTAyMTMiLCJpbXBlcnNvbmF0ZWQiOmZhbHNlLCJyZWFsVXNlcklkIjoiMDc4ZDg4ZDRmZjkzZmYwNzc0YzFhYTlkMDUwZjMzNDkiLCJpYXQiOjE3ODY2MTc0OTcsImV4cCI6MTc5NDM5MzQ5N30.cKYmssjcdyvxbrArsdjC2WO_Shey5dS-c7VdhlaKo6ZCKS7e6ugc0KhnTIR0y0cq4DpKyk1s7CTHdQByL2UsMKqxskSAksgZKk8lxJg48wdpSqpjpgtPygEQA5NxemBXAX5O1cPQkVPch6ddKeC1v647AFBukJrKf8DaPTcsJbj04G-KgHL-tAJ7VcX2KK2vTJLg6mTxpDGWiNshSLPxTDXgaqglgvyKPkM8WR1sAu20DNIfqZpMsPMd69qrujfpcKPWwx_U3yAqy54hcIEJ-t5rKXS3z0_ypOvSDxLI8faQcJ6ZUr0Wa2AiV8j85hyd83bVtrnM-8dZI6NwIWIXNJEGHpZx5YqFJtT1UUnKxObQ2HbE9w6Hz_3zGJJVEVKaJseO64qeuCOs2HEZ2LTpDKcOtcE9Rhgry_KSa9V1-m9RGwcPkf3G5hQvVgzeMY_JyOky1QOjJ3aLcesrGIIX5-QINgdZD5FtoWseywz5ByEVq2Thc6gshbIFZuvHweLwGpW1JML6lvzdQdElJ2Urf9M9YUpv4XOHoQCgyjfjPEpHrq70Yxt2OO1PdyHNkSPliwklA_nullCZlU4qULCZnNrttzGKv8DvS9Etjhe0l3Hpk3qmzbvSlAP1F8Z2_LKfQR_lnFktN90PmIY-4vtQWaFatkmtQ0qsjf2jQggwEC8")

LOGIN, PASSWORD, SERVER = range(3)

# ==========================================
# 1. إعداد قاعدة البيانات (SQLite)
# ==========================================
def init_db():
    conn = sqlite3.connect("trading_bot.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            account_id TEXT,
            login TEXT,
            server TEXT,
            status TEXT DEFAULT 'disconnected'
        )
    """)
    conn.commit()
    conn.close()

init_db()

def save_user_account(user_id, account_id, login, server):
    conn = sqlite3.connect("trading_bot.db")
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO users (user_id, account_id, login, server, status)
        VALUES (?, ?, ?, ?, 'connected')
    """, (user_id, account_id, login, server))
    conn.commit()
    conn.close()

def get_user_account(user_id):
    conn = sqlite3.connect("trading_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT account_id, login, server, status FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row

# ==========================================
# 2. كلاس التعامل مع MetaApi (مع Lazy Import)
# ==========================================
class MetaTradingEngine:
    def __init__(self, token: str):
        self.token = token

    async def add_and_deploy_account(self, name: str, login: str, password: str, server: str) -> str:
        # استيراد محلي لتفادي مشكلة Event Loop في Python 3.13
        from metaapi_cloud_sdk import MetaApi
        api = MetaApi(token=self.token)

        account = await api.metatrader_account_api.create_account({
            'name': name,
            'type': 'cloud',
            'login': login,
            'password': password,
            'server': server,
            'platform': 'mt5',
            'magic': 100000
        })

        # الانتظار حتى النشر وتوفير الاتصال
        await account.deploy()
        return account.id

    async def execute_market_order(self, account_id: str, symbol: str, action: str, volume: float, sl: float = None, tp: float = None):
        from metaapi_cloud_sdk import MetaApi
        api = MetaApi(token=self.token)

        account = await api.metatrader_account_api.get_account(account_id)
        connection = account.get_rpc_connection()
        await connection.connect()
        await connection.wait_synchronized()

        action_type = 'ORDER_TYPE_BUY' if action.upper() == 'BUY' else 'ORDER_TYPE_SELL'

        trade_request = {
            'actionType': action_type,
            'symbol': symbol,
            'volume': volume,
        }
        if sl: trade_request['stopLoss'] = sl
        if tp: trade_request['takeProfit'] = tp

        result = await connection.create_market_buy_order(symbol, volume, sl, tp) if action.upper() == 'BUY' else await connection.create_market_sell_order(symbol, volume, sl, tp)
        return result

# ==========================================
# 3. معالجات تليجرام (Telegram Handlers)
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    account = get_user_account(user_id)

    keyboard = []
    if account and account[3] == 'connected':
        status_text = f"✅ حسابك متصل برقم: `{account[1]}` على سيرفر `{account[2]}`"
        keyboard = [
            [InlineKeyboardButton("📊 حالة الحساب", callback_data="status")],
            [InlineKeyboardButton("📈 فتح صفقة شراء BUY", callback_data="buy"), InlineKeyboardButton("📉 فتح صفقة بيع SELL", callback_data="sell")],
            [InlineKeyboardButton("🛑 قطع الاتصال", callback_data="disconnect")]
        ]
    else:
        status_text = "👋 أهلاً بك! لم تقم بربط حساب MetaTrader 5 بعد."
        keyboard = [
            [InlineKeyboardButton("🔗 ربط حساب MT5 جديد", callback_data="connect_mt5")]
        ]

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(status_text, parse_mode="Markdown", reply_markup=reply_markup)

async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "connect_mt5":
        await query.edit_message_text("يرجى إرسال **رقم الحساب (Login)** الخاص بك على MT5:")
        return LOGIN
    elif query.data == "status":
        account = get_user_account(query.from_user.id)
        await query.edit_message_text(f"معلومات الحساب الحالي:\nرقم الحساب: {account[1]}\nالسيرفر: {account[2]}\nالحالة: نشط ✅")

async def get_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['login'] = update.message.text.strip()
    await update.message.reply_text("تم حفظ رقم الحساب. الآن يرجى إرسال **كلمة المرور (Password)**:")
    return PASSWORD

async def get_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['password'] = update.message.text.strip()
    await update.message.reply_text("تم حفظ كلمة المرور. الآن أرسل **اسم السيرفر (Server)** بالظبط (مثال: Exness-MT5Trial6):")
    return SERVER

async def get_server(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['server'] = update.message.text.strip()
    user_id = update.effective_user.id

    await update.message.reply_text("⏳ جاري الربط والنشر عبر MetaApi... قد يستغرق هذا بضع ثوانٍ.")

    try:
        engine = MetaTradingEngine(META_API_TOKEN)
        account_id = await engine.add_and_deploy_account(
            name=f"User_{user_id}",
            login=context.user_data['login'],
            password=context.user_data['password'],
            server=context.user_data['server']
        )

        save_user_account(user_id, account_id, context.user_data['login'], context.user_data['server'])
        await update.message.reply_text("🎉 تم ربط حسابك بنجاح وسحب البيانات! يمكنك الآن التداول مباشرة.")
    except Exception as e:
        logger.error(f"Error connecting account: {e}")
        await update.message.reply_text(f"❌ حدث خطأ أثناء الاتصال بالسيرفر:\n`{str(e)}`\nتأكد من البيانات وأعد المحاولة عبر /start", parse_mode="Markdown")

    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("تم إلغاء عملية الربط.")
    return ConversationHandler.END

# ==========================================
# 4. تشغيل التطبيق (Application Builder)
# ==========================================
def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(button_click, pattern="^connect_mt5$")],
        states={
            LOGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_login)],
            PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_password)],
            SERVER: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_server)],
        },
        fallbacks=[CommandHandler("cancel", cancel)]
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(button_click))

    print("🚀 تم تشغيل البوت متعدد المستخدمين (Multi-User Engine V3)...")
    app.run_polling()

if __name__ == "__main__":
    main()

