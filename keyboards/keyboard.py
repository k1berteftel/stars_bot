from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup


BUY_STARS_TEXT = "Купить звезды"
BUY_STARS_EMOJI_ID = "5463289097336405244"

buy_stars_reply_keyboard = ReplyKeyboardMarkup(
    keyboard=[[
        KeyboardButton(text=BUY_STARS_TEXT, icon_custom_emoji_id=BUY_STARS_EMOJI_ID)
    ]],
    resize_keyboard=True,
    is_persistent=True,
)

async def get_sub_keyboard() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text='Наш канал', url='https://t.me/TrustStarsNews', icon_custom_emoji_id="4985577743476327819")],
        ]
    )
    return keyboard