import asyncio
import logging
import json
import re
import zipfile
import io
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, BufferedInputFile
from aiogram.filters import Command
import aiohttp

# ⚠️ ВСТАВЬ ТОКЕН БОТА ОТ @BotFather
API_TOKEN = '8899021448:AAG_-7uD3xgakW0ElDLz7LBcoVnTFS7efVM'

logging.basicConfig(level=logging.INFO)

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# Настройки API Max (уточни URL если не работает)
MAX_API_URL = "https://api.max.ru/v1/user/me"  # Попробуй этот или замени на рабочий

async def check_max_token_real(token: str):
    """
    Реальная проверка токена через API Max
    Возвращает: 'alive', 'dead', 'spam', 'error'
    """
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.0'
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                MAX_API_URL, 
                headers=headers, 
                timeout=15,
                ssl=False  # Иногда помогает с SSL ошибками
            ) as resp:
                
                if resp.status == 200:
                    data = await resp.json()
                    # Если есть user_id или username - токен живой
                    if 'id' in data or 'username' in data or 'user' in data:
                        return 'alive'
                    return 'alive'
                    
                elif resp.status == 401:
                    return 'dead'
                elif resp.status == 403:
                    return 'spam'
                elif resp.status == 429:
                    return 'spam'  # Rate limit = спам
                else:
                    return 'dead'
                    
    except aiohttp.ClientError as e:
        logging.error(f"Connection error: {e}")
        return 'error'
    except Exception as e:
        logging.error(f"Check error: {e}")
        return 'error'

def extract_token(text: str):
    """Извлекает токен из текста"""
    text = text.strip()
    
    # Пробуем JSON
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            for key in ['token', 'access_token', 'login_token', 'session', 'auth_token', 'Bearer']:
                if key in data and data[key]:
                    return str(data[key]).strip().strip('"\'')
        elif isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict):
                for key in ['token', 'access_token']:
                    if key in data[0]:
                        return str(data[0][key]).strip()
            elif isinstance(data[0], str):
                return data[0].strip()
    except:
        pass
    
    # Ищем в тексте (Bearer token или длинная строка)
    patterns = [
        r'Bearer\s+([a-zA-Z0-9_\-\.]+)',
        r'"token"\s*:\s*"([^"]+)"',
        r"'token'\s*:\s*'([^']+)'",
        r'[a-zA-Z0-9_-]{40,}',  # Длинный токен
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            token = match.group(1) if match.groups() else match.group(0)
            return token.strip()
    
    # Просто первая длинная строка
    lines = text.split('\n')
    for line in lines:
        line = line.strip().strip('"\'')
        if len(line) >= 30 and len(line) < 2000:
            if ' ' not in line and '\t' not in line:
                return line
    
    return None

async def process_archive(content: bytes, filename: str = "archive"):
    """Обработка ZIP архива"""
    results = []
    
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            files = [n for n in z.namelist() if n.endswith(('.txt', '.json', '.js'))]
            
            for name in files:
                try:
                    with z.open(name) as f:
                        file_content = f.read().decode('utf-8', errors='ignore')
                        phone = name.split('/')[-1].replace('.txt', '').replace('.json', '')
                        token = extract_token(file_content)
                        
                        if token:
                            status = await check_max_token_real(token)
                            results.append((phone, token[:20] + "...", status))
                        else:
                            results.append((phone, "N/A", "not_found"))
                except Exception as e:
                    results.append((name, "N/A", f"error: {str(e)[:15]}"))
                    
    except Exception as e:
        return [("ZIP", "N/A", f"error: {str(e)[:20]}")]
    
    return results

async def process_single_file(content: bytes, filename: str):
    """Обработка одиночного файла"""
    results = []
    
    try:
        text = content.decode('utf-8', errors='ignore')
        
        # Если несколько строк - каждая как отдельный токен
        lines = text.split('\n')
        line_num = 0
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            line_num += 1
            token = extract_token(line)
            
            if token:
                status = await check_max_token_real(token)
                results.append((f"{filename}:{line_num}", token[:20] + "...", status))
        
        # Если не нашли построчно, пробуем весь файл как один токен
        if not results:
            token = extract_token(text)
            if token:
                status = await check_max_token_real(token)
                results.append((filename, token[:20] + "...", status))
            else:
                results.append((filename, "N/A", "not_found"))
                
    except Exception as e:
        results.append((filename, "N/A", f"error: {str(e)[:20]}"))
    
    return results

@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "🔥 <b>MAX Session CHECKER BY BELOW</b>\n\n"
        "📤 Отправь файл:\n"
        "• <code>.txt</code> - текстовый файл с токеном\n"
        "• <code>.json</code> - JSON с токеном\n"  
        "• <code>.zip</code> - архив с файлами токенов\n\n"
        "✅ Проверяю: 🟢 Живой · 🔴 Мертвый · 🟡 Спам"
    )

@dp.message(F.document)
async def check_file(message: Message):
    doc = message.document
    filename = doc.file_name.lower()
    
    # Проверяем расширение
    if not any(filename.endswith(ext) for ext in ['.txt', '.json', '.js', '.zip']):
        await message.answer("❌ Только .txt, .json, .js или .zip")
        return
    
    await message.answer(f"📥 Скачиваю {doc.file_name}...")
    
    try:
        file = await bot.get_file(doc.file_id)
        downloaded = await bot.download_file(file.file_path)
        content = downloaded.read()
    except Exception as e:
        await message.answer(f"❌ Ошибка скачивания: {e}")
        return
    
    await message.answer("🔍 Проверяю токены...")
    
    # Обрабатываем по типу файла
    if filename.endswith('.zip'):
        results = await process_archive(content, doc.file_name)
    else:
        results = await process_single_file(content, doc.file_name)
    
    if not results:
        await message.answer("❌ Токены не найдены в файле")
        return
    
    # Формируем отчет
    alive = dead = spam = error = 0
    lines = []
    
    for name, token_preview, status in results:
        if status == 'alive':
            icon = "🟢 Живой"
            alive += 1
        elif status == 'spam':
            icon = "🟡 Спам"
            spam += 1
        elif status == 'dead':
            icon = "🔴 Мертвый"
            dead += 1
        else:
            icon = f"⚠️ {status}"
            error += 1
        
        lines.append(f"{name} - {icon}")
    
    # Итоговая статистика
    header = f"📊 Результат: {len(results)} шт | 🟢{alive} 🔴{dead} 🟡{spam} ⚠️{error}\n\n"
    report = header + "\n".join(lines)
    
    # Отправляем
    if len(report) > 4000:
        file = BufferedInputFile(report.encode(), filename="check_result.txt")
        await message.answer_document(file, caption=f"📊 Проверено: {len(results)}")
    else:
        await message.answer(report)

@dp.message(F.text)
async def check_text(message: Message):
    token = extract_token(message.text)
    
    if not token:
        await message.answer("❌ Токен не найден в тексте")
        return
    
    await message.answer("🔍 Проверяю токен...")
    
    status = await check_max_token_real(token)
    
    if status == 'alive':
        await message.answer(f"🟢 <b>Живой</b>\n<code>{token[:50]}...</code>")
    elif status == 'spam':
        await message.answer(f"🟡 <b>Спам</b>\n<code>{token[:50]}...</code>")
    elif status == 'dead':
        await message.answer(f"🔴 <b>Мертвый</b>\n<code>{token[:50]}...</code>")
    else:
        await message.answer(f"⚠️ <b>Ошибка проверки</b>\n<code>{token[:50]}...</code>")

if __name__ == '__main__':
    asyncio.run(dp.start_polling(bot))