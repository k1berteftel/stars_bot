import asyncio
import datetime
import json
import random
import hashlib
import hmac
import uuid
from typing import Literal

from cachetools import TTLCache

from aioplatega import Platega, PaymentDetails, PaymentMethodInt, PlategaAPIError
from aiohttp import ClientSession, BasicAuth
from aiocryptopay import AioCryptoPay, Networks

from utils.build_ids import get_random_id
from config_data.config import Config, load_config


cache = TTLCache(
    maxsize=1000,
    ttl=60 * 1
)


USDT_RUB = 0
TON_USDT = 0


config: Config = load_config()

oxa_api_key = config.oxa.api_key

crypto_bot = AioCryptoPay(token=config.crypto_bot.token, network=Networks.MAIN_NET)


def _get_signature(data: dict, api_key: str):
    sorted_data = dict(sorted(data.items(), key=lambda item: item[0]))
    message = '|'.join(str(v) for v in sorted_data.values())
    print(message)
    signature = hmac.new(
        key=api_key.encode('utf-8'),
        msg=message.encode('utf-8'),
        digestmod=hashlib.sha256
    ).hexdigest()
    sorted_data['signature'] = signature
    return sorted_data


def _get_lava_signature(params: dict):
    secret_key = config.lava.secret_key_1
    body = json.dumps(params)
    signature = hmac.new(secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()
    return signature


def generate_unique_nonce():
    """Генерирует уникальный nonce"""
    timestamp = int(datetime.datetime.today().timestamp() * 1000)  # миллисекунды
    random_part = random.randint(1000, 9999)
    return int(f"{timestamp}{random_part}")


async def get_oxa_payment_data(amount: int | float):
    url = 'https://api.oxapay.com/v1/payment/invoice'
    headers = {
        'merchant_api_key': oxa_api_key,
        'Content-Type': 'application/json'
    }
    data = {
        'amount': float(amount),
        'mixed_payment': False
    }
    async with ClientSession() as session:
        async with session.post(url, json=data, headers=headers) as resp:
            if resp.status != 200:
                print(await resp.json())
                print(resp.status)
            data = await resp.json()
            print(data)
            print(type(data['status']), data['status'])
            if data['status'] == 429:
                print('status', data['status'])
                return await get_oxa_payment_data(amount)
    return {
        'url': data['data']['payment_url'],
        'id': data['data']['track_id']
    }

# print(asyncio.run(get_oxa_payment_data(11.11)))


async def get_crypto_payment_data(amount: int | float):
    invoice = await crypto_bot.create_invoice(asset='USDT', amount=amount)
    return {
        'url': invoice.mini_app_invoice_url,
        'id': invoice.invoice_id
    }


async def get_p2p_sbp(amount: int):
    url = 'https://p2pkassa.live/api/v1/acquiring'
    order_id = get_random_id()
    data = {
        'project_id': 386,
        'order_id': order_id,
        'amount': float(amount),
        'currency': 'RUB',
        'method': 'sbp',
    }
    join_string = f"{config.p2p.api_key}{order_id}{386}{float(amount):.2f}RUB"
    auth_token = hashlib.sha512(join_string.encode('utf-8')).hexdigest()
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {auth_token}'
    }
    async with ClientSession() as session:
        async with session.post(url, json=data, headers=headers) as resp:
            if resp.status != 200:
                print(await resp.json())
                print(resp.status)
                return False
            data = await resp.content.read()
            data = json.loads(data.decode('utf-8'))
    return {
        'url': data['link'],
        'id': data['id'],
        'order_id': order_id
    }


async def get_paypear_sbp(amount: float, app_id: int) -> dict | bool:
    url = 'https://api.paypear.ru/v1/payment/'
    auth = BasicAuth(str(config.paypear.shop_id), config.paypear.secret_key)
    headers = {
        'Idempotence-Key': str(uuid.uuid4()),
        'Content-Type': 'application/json'
    }
    data = {
        'amount': {
            'value': float(amount),
            'currency': 'RUB'
        },
        'confirmation': {
            'type': 'redirect',
            'return_url': 'https://t.me/TrustStarsBot'
        },
        'order_id': str(uuid.uuid4()),
        'payment_method_data': {
            'type': 'sbp'
        },
        'metadata': {
            'app_id': str(app_id)
        },
        'webhook_url': 'https://stars-bot.ru/payments/paypear'
    }
    async with ClientSession() as session:
        async with session.post(url, json=data, headers=headers, auth=auth) as resp:
            if resp.status not in [200, 201]:
                print(await resp.text())
                try:
                    print(await resp.json())
                except Exception:
                    ...
                return False
            data = await resp.json()
            if not data.get('success'):
                return False
            url = data['result']['confirmation'].get('confirmation_url')
    return {
        'url': url
    }


async def get_platega_sbp(amount: float, app_id: int, user_id: int):
    client = Platega(
        merchant_id=config.platega.merchant_id,
        secret=config.platega.secret_key
    )
    try:
        data = await client.create_transaction(
            payment_method=PaymentMethodInt.SBP_QR,
            payment_details=PaymentDetails(
                amount=float(amount),
                currency='RUB'
            ),
            description=f'TgId:{user_id}',
            return_url='https://t.me/TrustStarsBot',
            failed_url='https://t.me/TrustStarsBot',
            payload=str(app_id)
        )
        # print(data.transaction_id, int(data.transaction_id), str(data.transaction_id))
        return {
            'url': data.redirect
        }
    except PlategaAPIError as err:
        print(err)
        return False
    except Exception as err:
        print(err)
        return False
    finally:
        try:
            await client.close()
        except Exception:
            ...


#print(asyncio.run(get_platega_sbp(100, 502342, 825353281)))


async def get_freekassa_card(user_id: int, amount: float, app_id: int):
    url = 'https://api.fk.life/v1/orders/create'
    data = {
        'shopId': 32219,
        'nonce': generate_unique_nonce(),
        'us_userId': str(user_id),
        'us_appId': str(app_id),
        'i': 36,
        'email': f'{user_id}@telegram.org',
        'ip': '80.80.116.211',
        'amount': str(amount),
        'currency': 'RUB',
        'paymentId': app_id
    }
    data = _get_signature(data, config.freekassa.api_key)
    async with ClientSession() as session:
        async with session.post(url, json=data) as resp:
            if resp.status != 200:
                print(await resp.json())
                print(resp.status)
                return False
            data = await resp.json()
            # data['orderId']  # ID заказа: int
    return {
        'url': data['location'],
    }


async def get_freekassa_sbp(user_id: int, amount: float, app_id: int):
    url = 'https://api.fk.life/v1/orders/create'
    data = {
        'shopId': 32219,
        'nonce': generate_unique_nonce(),
        'us_userId': str(user_id),
        'us_appId': str(app_id),
        'i': 44,
        'email': f'{user_id}@telegram.org',
        'ip': '80.80.116.211',
        'amount': str(amount),
        'currency': 'RUB',
        'paymentId': app_id
    }
    data = _get_signature(data, config.freekassa.api_key)
    async with ClientSession() as session:
        async with session.post(url, json=data) as resp:
            if resp.status != 200:
                print(await resp.json())
                print(resp.status)
                return False
            data = await resp.json()
            # data['orderId']  # ID заказа: int
            print(data)
    return {
        'url': data['location'],
    }

# print(asyncio.run(get_freekassa_sbp(825353281, 140000, 502342)))


async def get_freekassa_crypto(user_id: int, amount: float, app_id: int):
    url = 'https://api.fk.life/v1/orders/create'
    data = {
        'shopId': 32219,
        'nonce': generate_unique_nonce(),
        'us_userId': str(user_id),
        'us_appId': str(app_id),
        'i': 44,
        'email': f'{user_id}@telegram.org',
        'ip': '80.80.116.211',
        'amount': str(amount),
        'currency': 'RUB',
        'paymentId': app_id
    }
    data = _get_signature(data, config.freekassa.api_key)
    async with ClientSession() as session:
        async with session.post(url, json=data) as resp:
            if resp.status != 200:
                print(await resp.json())
                print(resp.status)
                return False
            data = await resp.json()
            # data['orderId']  # ID заказа: int
            print(data)
    return {
        'url': data['location'],
    }


async def get_lava_payment(user_id: int, amount: float, app_id: int, description: str, payment_type: Literal['sbp', 'card']):
    url = 'https://api.lava.ru/business/invoice/create'
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/json'
    }
    data = {
        'sum': amount,
        'orderId': f'order-{random.randint(1000, 10000)}',
        'shopId': config.lava.shop_id,
        'hookUrl': 'https://stars-bot.ru/payments/lava',
        'customFields': f'"user_id": {user_id}, "app_id": {app_id}',
        'comment': description,
        'successUrl': 'https://t.me/TrustStarsBot',
        'failUrl': 'https://t.me/TrustStarsBot',
        'expire': 60 * 15,
        'includeService': payment_type
    }
    headers['Signature'] = _get_lava_signature(data)
    async with ClientSession() as session:
        async with session.post(url, json=data, headers=headers) as res:
            if res.status != 200:
                try:
                    print(await res.json())
                except Exception:
                    print(await res.text())
                print(res.status)
                return False
            data = await res.json()
            if data.get('status') != 200:
                print(data)
                return False
            url = data['data'].get('url')
    return {
        'url': url
    }


# utils/payments/create.py из 43362d2

async def get_cardlink_sbp(amount: str | float, app_id: int, user_id: int, username: str, **kwargs):
    payment_type = kwargs.get('payment_type', 'stars')
    currency = kwargs.get('currency') or kwargs.get('stars', 1)

    url = f'https://cardlink.link/api/v1/bill/create'
    headers = {
        'Authorization': f'Bearer {config.cardlink.token}'
    }

    if payment_type == 'stars':
        price = str(kwargs.get('rate')) if kwargs.get('rate') else (str(round(float(amount) / int(currency), 2)) if currency else str(amount))
        item = {
            'name': 'Stars',
            'extra': {
                'telegram_username': username,
                'telegram_id': str(user_id)
            },
            'price': price,
            'category': 'digital/stars',
            'quantity': str(currency)
        }
    elif payment_type == 'premium':
        item = {
            'name': f'Telegram Premium {currency} мес.',
            'extra': {
                'telegram_username': username,
                'telegram_id': str(user_id)
            },
            'price': str(amount),
            'category': 'digital/subscription/premium',
            'quantity': '1'
        }
    elif payment_type == 'deleted_gift':
        gift = kwargs.get('gift_name', 'Gift')
        item = {
            'name': f'Подарок {gift}',
            'extra': {
                'telegram_username': username,
                'telegram_id': str(user_id)
            },
            'price': str(amount),
            'category': 'digital/gift',
            'quantity': '1'
        }
    else:
        item = {
            'name': f'TON {currency}',
            'extra': {
                'telegram_username': username,
                'telegram_id': str(user_id)
            },
            'price': str(amount),
            'category': 'digital/currency',
            'quantity': '1'
        }

    data = {
        'amount': float(amount),
        'shop_id': config.cardlink.shop_id,
        'order_id': f'order-{app_id}',
        'description': f'Оплата заказа {app_id}',
        'items': [
            item
        ],
        'type': 'normal',
        'currency_in': 'RUB',
        'payer_email': f'{user_id}@telegram.org',
        'payer_pays_commission': 1
    }
    try:
        async with ClientSession() as session:
            async with session.post(url, headers=headers, json=data) as res:
                if res.status != 200:
                    return False
                res_data = await res.json()
                if str(res_data.get('success')).lower() != 'true':
                    return False
                return {
                    'id': res_data.get('bill_id'),
                    'url': res_data.get('link_page_url'),
                    'link_page_url': res_data.get('link_page_url')
                }
    except Exception:
        return False


async def check_cardlink_payment(bill_id: str) -> bool:
    url = 'https://cardlink.link/api/v1/bill/status'
    headers = {
        'Authorization': f'Bearer {config.cardlink.token}'
    }
    params = {
        'id': bill_id
    }
    try:
        async with ClientSession() as session:
            async with session.get(url, headers=headers, params=params) as res:
                if res.status not in [200, 201]:
                    return False
                data = await res.json()
                status = data.get('status') or (data.get('data', {}).get('status') if isinstance(data.get('data'), dict) else None)
                return status in ['SUCCESS', 'OVERPAID']
    except Exception:
        return False



async def check_p2p_sbp(order_id: str, id: str):
    async with ClientSession() as session:
        url = 'https://p2pkassa.live/api/v1/getpayAcquiring'
        join_string = f"{config.p2p.api_key}{id}{order_id}{386}"
        data = {
            'id': id,
            'order_id': order_id,
            'project_id': 386
        }
        auth_token = hashlib.sha512(join_string.encode('utf-8')).hexdigest()
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {auth_token}'
        }
        async with session.post(url, json=data, headers=headers) as resp:
            if resp.status != 200:
                return False
            data = await resp.json()
            if data['status'] == 'PAID':
                return True
            return False


async def check_oxa_payment(track_id: str, counter: int = 1) -> bool:
    url = 'https://api.oxapay.com/v1/payment/' + track_id
    headers = {
        'merchant_api_key': oxa_api_key,
        'Content-Type': 'application/json'
    }
    async with ClientSession() as session:
        async with session.get(url, headers=headers) as resp:
            if resp.status != 200:
                print('oxa check error', await resp.json())
                return False
            try:
                data = await resp.json()
            except Exception:
                if counter >= 5:
                    return False
                return await check_oxa_payment(track_id, counter+1)
    if data['data']['status'] == 'paid':
        return True
    return False


async def check_crypto_payment(invoice_id: int) -> bool:
    invoice = await crypto_bot.get_invoices(invoice_ids=invoice_id)
    if invoice.status == 'paid':
        return True
    return False


async def _get_usdt_rub() -> float:
    global USDT_RUB
    url = 'https://open.er-api.com/v6/latest/USD'
    cached = cache.get('usdt_rub')
    if cached:
        return cached
    try:
        async with ClientSession() as session:
            async with session.get(url) as res:
                data = await res.json()
                rub = float(data['rates']['RUB'])
        cache['usdt_rub'] = rub
        USDT_RUB = rub
        return rub
    except Exception:
        return USDT_RUB


async def _get_ton_usdt() -> float:
    global TON_USDT
    url = 'https://api.coingecko.com/api/v3/coins/the-open-network'
    cached = cache.get('ton_usdt')
    if cached:
        return cached
    try:
        async with ClientSession() as session:
            async with session.get(url) as res:
                resp = await res.json()
                ton = float(resp['market_data']['current_price']['usd'])
            cache['ton_usdt'] = ton
            TON_USDT = ton
        return ton
    except Exception:
        return TON_USDT


async def testing(amount: float, user_id: int, username: str, app_id: int):
    shop_id = ''
    token = ''
    url = f'https://cardlink.link/api/v1/bill/create'
    headers = {
        'Authorization': f'Bearer {token}'
    }
    data = {
        'amount': float(amount),
        'shop_id': shop_id,
        'order_id': f'order-{app_id}',
        'description': 'Тест платеж',
        'items': [
            {
                'name': 'Stars',
                'extra': {
                'telegram_username': username,
                    'telegram_id': str(user_id)
                },
                'price': '1.3',
                'category': 'digital/stars',
                'quantity': '50'
            }
        ],
        'type': 'normal',
        'currency_in': 'RUB',
        'payer_email': f'{user_id}@telegram.org'
    }
    async with ClientSession() as session:
        async with session.post(url, headers=headers, json=data) as res:
            data = await res.json()
            print(res.status)
            print(data)


    # ручная проверка статуса
    # order_id = 'AmJAALlW0v'
    # url = 'https://cardlink.link/api/v1/bill/status'
    # headers = {
    #     'Authorization': f'Bearer {token}'
    # }
    # data = {
    #     'id': order_id
    # }
    # async with ClientSession() as session:
    #     async with session.get(url, headers=headers, json=data) as res:
    #         data = await res.json()
    #         print(res.status)
    #         print(data)
    #         if res.status not in [200, 201]:
    #             return
    #         return data.get('status') in ['SUCCESS', 'OVERPAID']





