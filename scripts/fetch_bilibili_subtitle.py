#!/usr/bin/env python3
"""
B站字幕获取脚本
用法: python fetch_bilibili_subtitle.py <BV号> [--cookie SESSDATA值]
输出: 纯文本字幕内容（stdout）
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.parse

import requests

MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52
]


def get_mixin_key(img_key: str, sub_key: str) -> str:
    raw = img_key + sub_key
    mixed = ''.join(raw[i] for i in MIXIN_KEY_ENC_TAB)
    return mixed[:32]


def sign_wbi(params: dict, img_key: str, sub_key: str) -> dict:
    params = dict(params)
    params['wts'] = round(time.time())
    params = dict(sorted(params.items()))
    params = {
        k: ''.join(c for c in str(v) if c not in "!'()*")
        for k, v in params.items()
    }
    query = urllib.parse.urlencode(params)
    mixin_key = get_mixin_key(img_key, sub_key)
    params['w_rid'] = hashlib.md5((query + mixin_key).encode()).hexdigest()
    return params


def get_wbi_keys(session: requests.Session) -> tuple:
    resp = session.get('https://api.bilibili.com/x/web-interface/nav')
    data = resp.json()['data']['wbi_img']
    img_key = data['img_url'].rsplit('/', 1)[1].split('.')[0]
    sub_key = data['sub_url'].rsplit('/', 1)[1].split('.')[0]
    return img_key, sub_key


def get_video_info(session: requests.Session, bvid: str) -> dict:
    url = 'https://api.bilibili.com/x/web-interface/view'
    resp = session.get(url, params={'bvid': bvid})
    result = resp.json()
    if result.get('code') != 0:
        raise Exception(f"获取视频信息失败: {result.get('message', '未知错误')}")
    data = result['data']
    return {
        'aid': data['aid'],
        'cid': data['cid'],
        'title': data['title'],
        'pages': data.get('pages', [])
    }


def get_subtitles(session: requests.Session, bvid: str, cid: int, img_key: str, sub_key: str) -> list:
    params = sign_wbi({'bvid': bvid, 'cid': cid}, img_key, sub_key)
    url = 'https://api.bilibili.com/x/player/wbi/v2'
    resp = session.get(url, params=params)
    data = resp.json()
    if data.get('code') != 0:
        raise Exception(f"获取字幕列表失败: {data.get('message', '未知错误')}")
    return data['data'].get('subtitle', {}).get('subtitles', [])


def download_subtitle(session: requests.Session, subtitle_url: str) -> dict:
    if subtitle_url.startswith('//'):
        subtitle_url = 'https:' + subtitle_url
    resp = session.get(subtitle_url)
    return resp.json()


def subtitle_json_to_text(sub_json: dict) -> str:
    """将B站BCC格式字幕转为纯文本，保留时间戳信息作为段落分隔参考。"""
    body = sub_json.get('body', [])
    if not body:
        return ""

    lines = []
    current_paragraph = []
    last_end = 0.0

    for item in body:
        content = item.get('content', '').strip()
        if not content:
            continue
        start = item.get('from', 0.0)

        # 如果间隔超过2秒，开始新段落
        if current_paragraph and (start - last_end > 2.0):
            lines.append(''.join(current_paragraph))
            current_paragraph = []

        current_paragraph.append(content)
        last_end = item.get('to', start)

    if current_paragraph:
        lines.append(''.join(current_paragraph))

    return '\n\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='获取B站视频字幕')
    parser.add_argument('bvid', help='B站BV号，如 BV1xxxxxx')
    parser.add_argument('--cookie', default=None, help='SESSDATA cookie值（可选）')
    args = parser.parse_args()

    bvid = args.bvid
    sessdata = args.cookie

    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.bilibili.com/'
    })

    if sessdata:
        session.cookies.set('SESSDATA', sessdata, domain='.bilibili.com')

    try:
        info = get_video_info(session, bvid)
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] 视频标题: {info['title']}", file=sys.stderr)
    print(f"[INFO] BV号: {bvid}, CID: {info['cid']}", file=sys.stderr)

    try:
        img_key, sub_key = get_wbi_keys(session)
        subtitles = get_subtitles(session, bvid, info['cid'], img_key, sub_key)
    except Exception as e:
        print(f"[ERROR] 获取字幕列表失败: {e}", file=sys.stderr)
        sys.exit(1)

    if not subtitles:
        print("[ERROR] 该视频没有可用的字幕", file=sys.stderr)
        sys.exit(1)

    # 优先选择中文字幕
    selected = None
    for sub in subtitles:
        if sub.get('lan', '').startswith('zh') or '中文' in sub.get('lan_doc', ''):
            selected = sub
            break
    if not selected:
        selected = subtitles[0]

    print(f"[INFO] 使用字幕: {selected.get('lan_doc', selected.get('lan', 'unknown'))}", file=sys.stderr)

    try:
        sub_json = download_subtitle(session, selected['subtitle_url'])
        text = subtitle_json_to_text(sub_json)
    except Exception as e:
        print(f"[ERROR] 下载字幕失败: {e}", file=sys.stderr)
        sys.exit(1)

    if not text.strip():
        print("[ERROR] 字幕内容为空", file=sys.stderr)
        sys.exit(1)

    # 输出格式: JSON包含元信息和纯文本字幕
    output = {
        'bvid': bvid,
        'title': info['title'],
        'subtitle_lang': selected.get('lan_doc', selected.get('lan', '')),
        'text': text
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
