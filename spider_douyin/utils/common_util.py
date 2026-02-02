import os
# from loguru import logger
from dotenv import load_dotenv

dy_auth = None
dy_live_auth = None
def load_env():
    global dy_auth, dy_live_auth
    load_dotenv()
    cookies_dy = os.getenv('DY_COOKIES')
    cookies_live = os.getenv('DY_LIVE_COOKIES')
    if not cookies_dy:
        raise RuntimeError("未检测到环境变量 DY_COOKIES，请在项目根目录 `.env` 中配置登录后的抖音 Cookie。")
    from builder.auth import DouyinAuth
    dy_auth = DouyinAuth()
    dy_auth.perepare_auth(cookies_dy, "", "")
    dy_live_auth = DouyinAuth()
    dy_live_auth.perepare_auth(cookies_live or "", "", "")
    return dy_auth

def init():
    media_base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../datas/media_datas'))
    json_base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../datas/json_datas'))
    for base_path in [media_base_path, json_base_path]:
        if not os.path.exists(base_path):
            os.makedirs(base_path)
            # logger.info(f'create {base_path}')
    cookies = load_env()
    base_path = {
        'media': media_base_path,
        'json': json_base_path,
        # backward-compatible alias (historically used for xlsx exports)
        'excel': json_base_path,
    }
    return cookies, base_path
