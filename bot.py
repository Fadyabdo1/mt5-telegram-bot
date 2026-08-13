# -*- coding: utf-8 -*-
import os
import sqlite3
import asyncio
import logging
from typing import Tuple, Dict

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler, 
    MessageHandler, ContextTypes, filters
)

# إعداد الـ Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# المفاتيح والرموز البيئية
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "812917116:AAHVqZ4SWltVXBQ9jEVuNM2X00wX__pstm8")
META_API_TOKEN = os.getenv("META_API_TOKEN", "evJhbGciOiJSUzUxMiIsInR5cCI6IkpXVCJ9...")

# الـ Account ID الثابت الخاص بك في MetaApi
META_ACCOUNT_ID = "Cb7c1391-b3aa-4eb0-bb28-05bcad0902de"

# ==========================================
# 1. كلاس التعامل مع MetaApi (RPC Connection)
# ==========================================
class MetaTradingEngine:
    def __init__(self, token: str, account_id: str):
        self.token = token
        self.account_id = account_id

    async def check_connection(self) -> bool:
        """ للتحقق من أن الحساب متصل وجاهز على MetaApi """
        try:
            from metaapi_cloud_sdk import MetaApi
            api = MetaApi(token=self.token)
            account = await api.metatrader_account_api.get_account(self.account_id)
            return account.state == 'DEPLOYED' or account.connection_status == 'CONNECTED'
        except Exception as e:
            logger.error(f"Error checking account status: {e}")
            return False

    async def execute_market_order(self, symbol: str, action: str, volume: float, sl: float = None, tp: float = None):
        """ تنفيذ صفقة شراء أو بيع مباشرة """
        from metaapi_cloud_sdk import MetaApi
        api = MetaApi(token=self.token)
        
        # جلب الحساب والاتصال عبر RPC
        account = await api.metatrader_account_api.get_account(self.account_id)
        connection = account.get_rpc_connection()
        await connection.connect()
        await connection.wait_synchronized()

        if action.upper() == 'BUY':
            result = await connection.create_market_buy_order(symbol, volume, sl, tp)
        else:
            result = await connection.create_market_sell_order(symbol, volume, sl, tp)
            
        return result

# ==========================================
# 2. معالجات تليجرام (Telegram Handlers)
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📊 حالة الاتصال بالحساب", callback_data="status")],
        [
            InlineKeyboardButton("📈 شراء EURUSD (0.01)", callback_data="buy_eurusd"),
            InlineKeyboardButton("📉 بيع EURUSD (0.01)", callback_data="sell_eurusd")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    welcome_text = (
        "👋 أهلاً بك في بوت التداول الآلي!\n\n"
        f"🔗 الحساب المربوط حالياً: `{META_ACCOUNT_ID}`\n"
        "اختر أحد الأوامر من القائمة أدناه لتنفيذ الصفقة مباشرة على MT5."
    )
    
    if update.message:
        await update.message.reply_text(welcome_text, parse_mode="Markdown", reply_markup=reply_markup)
    else:
        await update.callback_query.message.reply_text(welcome_text, parse_mode="Markdown", reply_markup=reply_markup)

async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    engine = MetaTradingEngine(META_API_TOKEN, META_ACCOUNT_ID)

    if query.data == "status":
        await query.edit_message_text("⏳ جاري التحقق من حالة الاتصال بـ MetaApi...")
        is_connected = await engine.check_connection()
        
        if is_connected:
            msg = "✅ الحساب نشط ومتصل بنجاح بسيرفر MT5!"
        else:
            msg = "⚠️ الحساب غير متصل حالياً، تأكد من الضغط على Deploy من لوحة تحكم MetaApi."
            
        await query.message.reply_text(msg)

    elif query.data in ["buy_eurusd", "sell_eurusd"]:
        action = "BUY" if query.data == "buy_eurusd" else "SELL"
        symbol = "EURUSD"
        volume = 0.01

        await query.message.reply_text(f"⏳ جاري تنفيذ صفقة {action} على {symbol} بحجم {volume}...")

        try:
            result = await engine.execute_market_order(symbol=symbol, action=action, volume=volume)
            await query.message.reply_text(
                f"🎉 **تم تنفيذ الصفقة بنجاح!**\n\n"
                f"• النوع: `{action}`\n"
                f"• الزوج: `{symbol}`\n"
                f"• الحجم: `{volume}`\n"
                f"• رقم الصفقة (Ticket): `{result.get('numericCode', 'N/A')}`",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Error executing trade: {e}")
            await query.message.reply_text(f"❌ حدث خطأ أثناء تنفيذ الصفقة:\n`{str(e)}`", parse_mode="Markdown")

# ==========================================
# 3. تشغيل التطبيق (Application Builder)
# ==========================================
def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_click))

    print("🚀 تم تشغيل البوت المباشر بنجاح مع MetaApi Account ID...")
    app.run_polling()

if __name__ == "__main__":
    main()
