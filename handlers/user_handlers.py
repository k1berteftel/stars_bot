from aiogram import F, Router
from aiogram.filters import CommandStart, CommandObject
from aiogram.enums import ChatType
from aiogram.types import Message
from aiogram_dialog import DialogManager, StartMode

from database.action_data_class import DataInteraction
from keyboards.keyboard import BUY_STARS_TEXT, buy_stars_reply_keyboard
from states.state_groups import startSG


user_router = Router()


@user_router.message(CommandStart())
async def start_dialog(msg: Message, dialog_manager: DialogManager, session: DataInteraction, command: CommandObject):
    args = command.args
    referral = None
    sub_referral = None
    join = None
    if args:
        link_ids = await session.get_links()
        ids = [i.link for i in link_ids]
        if args in ids:
            await session.add_admin(msg.from_user.id, msg.from_user.full_name)
            await session.del_link(args)
        if not await session.check_user(msg.from_user.id):
            deeplinks = await session.get_deeplinks()
            deep_list = [i.link for i in deeplinks]
            if args in deep_list:
                join = args
                deeplink = await session.get_deeplink_by_link(args)
                if deeplink:
                    await session.add_entry(deeplink.id)
            try:
                args = int(args)
                users = [user.user_id for user in await session.get_users()]
                if args in users:
                    referral = args
                    await session.add_refs(args)
            except Exception as err:
                print(err)
    await session.add_user(msg.from_user.id, msg.from_user.username if msg.from_user.username else 'Отсутствует',
                           msg.from_user.full_name, referral=referral, sub_referral=sub_referral, join=join)
    if dialog_manager.has_context():
        #await dialog_manager.reset_stack()
        await dialog_manager.done()
        try:
            await msg.bot.delete_message(chat_id=msg.from_user.id, message_id=msg.message_id - 1)
        except Exception:
            ...
    if msg.chat.type == ChatType.PRIVATE:
        await msg.answer(
            "Чтобы открыть покупку звёзд, нажмите кнопку внизу.",
            reply_markup=buy_stars_reply_keyboard,
        )
    await dialog_manager.start(state=startSG.start, mode=StartMode.RESET_STACK)


@user_router.message(F.chat.type == ChatType.PRIVATE, F.text == BUY_STARS_TEXT)
async def buy_stars_from_keyboard(msg: Message, dialog_manager: DialogManager):
    await dialog_manager.start(
        startSG.pay_menu if msg.from_user.username else startSG.get_username,
        data={"rate": "stars"},
        mode=StartMode.RESET_STACK,
    )


#@user_router.message()
#async def get_photo_id(msg: Message):
    #await msg.reply(msg.photo[-1].file_id)