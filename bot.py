import discord
from discord.ext import commands
import asyncio
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx
import os
from contextlib import asynccontextmanager
from urllib.parse import urlencode

# ===================== НАСТРОЙКИ =====================
TOKEN = "MTQ4OTU2MTQwMjM2NzgwMzU2NA.G8mxF8.FQo63VqwuokxZ_xpnqISrsIkQdv-ptZTvXbrj8"
CHANNEL_ID = 1489564040932884582          # ID канала для анкет

DISCORD_CLIENT_ID = "1489561402367803564"
DISCORD_CLIENT_SECRET = "5OsVXaWbr9nVd54ZyLwYJazfyc0Njyob"
REDIRECT_URI = "http://localhost:8000/callback"   # ← Добавьте этот адрес в Discord Developer Portal → OAuth2 → Redirects

# ====================================================

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)
pending_applications = {}

class ApplicationView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="✅ Принять", style=discord.ButtonStyle.green, custom_id="accept")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._process(interaction, True)

    @discord.ui.button(label="❌ Отклонить", style=discord.ButtonStyle.red, custom_id="reject")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._process(interaction, False)

    async def _process(self, interaction: discord.Interaction, accepted: bool):
        global pending_applications
        msg_id = interaction.message.id
        user_id = pending_applications.get(msg_id)

        if user_id:
            try:
                user = await bot.fetch_user(int(user_id))
                if user:
                    status = "одобрена" if accepted else "отклонена"
                    emoji = "✅" if accepted else "❌"
                    await user.send(f"{emoji} **Ваша заявка {status}!**\n\n{'Добро пожаловать к нам в состав 🎉' if accepted else 'К сожалению, на этот раз не получилось.'}")
            except: pass

        embed = interaction.message.embeds[0]
        embed.colour = 0x00ff00 if accepted else 0xff0000
        embed.set_footer(text=f"{'✅ Принято' if accepted else '❌ Отклонено'} • {interaction.user}")
        await interaction.response.edit_message(embed=embed, view=None)
        pending_applications.pop(msg_id, None)

@bot.event
async def on_ready():
    bot.add_view(ApplicationView())
    print(f"✅ Бот {bot.user} готов! Канал для анкет: {CHANNEL_ID}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(bot.start(TOKEN))
    yield

app = FastAPI(lifespan=lifespan)

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    discord_id = request.cookies.get("discord_id")
    display_name = request.cookies.get("display_name")
    avatar_url = request.cookies.get("avatar_url", "https://cdn.discordapp.com/embed/avatars/0.png")

    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()

    if discord_id and display_name:
        preview_html = f'''
            <img src="{avatar_url}" class="w-12 h-12 rounded-2xl ring-2 ring-[#7c3aed]">
            <div>
                <div class="font-semibold text-xl">{display_name}</div>
                <div class="text-[#c4b5fd] text-sm">ID: {discord_id}</div>
            </div>
        '''

        html = html.replace("{{DISPLAY_NAME}}", display_name)
        html = html.replace("{{DISCORD_ID}}", discord_id)
        html = html.replace("{{AVATAR_URL}}", avatar_url)
        html = html.replace("{{DISCORD_PREVIEW}}", preview_html)

        # Показываем панель авторизованного пользователя
        html = html.replace('id="user-section" class="hidden items-center gap-4"', 'id="user-section" class="items-center gap-4"')
        html = html.replace('id="login-section"', 'id="login-section" class="hidden"')
        html = html.replace('id="logged-in-content" class="hidden text-center"', 'id="logged-in-content" class="text-center"')
        html = html.replace('id="not-logged-content" class="text-center"', 'id="not-logged-content" class="hidden text-center"')
    else:
        html = html.replace('id="user-section" class="items-center gap-4"', 'id="user-section" class="hidden items-center gap-4"')
        html = html.replace('id="login-section" class="hidden"', 'id="login-section"')
        html = html.replace('id="logged-in-content" class="text-center"', 'id="logged-in-content" class="hidden text-center"')
        html = html.replace('id="not-logged-content" class="hidden text-center"', 'id="not-logged-content" class="text-center"')

    return HTMLResponse(content=html)

# Логин, callback, logout — без изменений (оставил как было)
@app.get("/login")
async def login():
    params = {"client_id": DISCORD_CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code", "scope": "identify", "prompt": "consent"}
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{urlencode(params)}")

@app.get("/callback")
async def callback(code: str = None):
    if not code: return RedirectResponse("/")
    token_data = {"client_id": DISCORD_CLIENT_ID, "client_secret": DISCORD_CLIENT_SECRET, "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI}
    async with httpx.AsyncClient() as client:
        token_resp = await client.post("https://discord.com/api/oauth2/token", data=token_data, headers={"Content-Type": "application/x-www-form-urlencoded"})
        token_json = token_resp.json()
        if "access_token" not in token_json: return RedirectResponse("/")
        access_token = token_json["access_token"]
        user_resp = await client.get("https://discord.com/api/users/@me", headers={"Authorization": f"Bearer {access_token}"})
        user = user_resp.json()

    discord_id = user["id"]
    display_name = user.get("global_name") or user["username"]
    avatar = user.get("avatar")
    avatar_url = f"https://cdn.discordapp.com/avatars/{discord_id}/{avatar}.png?size=256" if avatar else "https://cdn.discordapp.com/embed/avatars/0.png"

    response = RedirectResponse(url="/")
    response.set_cookie("discord_id", discord_id, max_age=2592000, httponly=True)
    response.set_cookie("display_name", display_name, max_age=2592000)
    response.set_cookie("avatar_url", avatar_url, max_age=2592000)
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/")
    response.delete_cookie("discord_id")
    response.delete_cookie("display_name")
    response.delete_cookie("avatar_url")
    return response

@app.post("/submit")
async def submit_application(request: Request):
    global pending_applications
    data = await request.json()
    discord_id = data.get("discord_id")
    if not discord_id:
        return {"status": "error", "message": "Не авторизован"}

    print(f"📨 Получена ЗАЯВКА В МОДЕРАЦИЮ от {discord_id}")

    channel = bot.get_channel(CHANNEL_ID)
    if not channel:
        print("❌ КАНАЛ НЕ НАЙДЕН!")
        return {"status": "error", "message": "Канал не найден"}

    embed = discord.Embed(
        title="🛡️ Заявка в модерацию",
        description=f"**Поступила заявка от <@{discord_id}>**",
        color=0x7c3aed,
        timestamp=discord.utils.utcnow()
    )
    embed.add_field(name="👤 Discord", value=f"{data.get('discord_username')} (ID: {discord_id})", inline=False)
    embed.add_field(name="🎂 Возраст", value=data.get("age", "—"), inline=True)
    embed.add_field(name="🌍 Часовой пояс", value=data.get("timezone", "—"), inline=True)
    embed.add_field(name="⏳ На сервере", value=data.get("time_on_server", "—"), inline=False)
    embed.add_field(name="🛠 Опыт модерации", value=data.get("experience", "—"), inline=False)
    embed.add_field(name="❓ Почему хочет быть модератором?", value=data.get("why_moderator", "—")[:1000], inline=False)
    embed.add_field(name="⏰ Доступность", value=data.get("availability", "—"), inline=False)
    embed.add_field(name="📝 Дополнительно", value=data.get("additional", "—") or "—", inline=False)
    embed.set_footer(text="Нажмите кнопку для рассмотрения")

    message = await channel.send(embed=embed, view=ApplicationView())
    pending_applications[message.id] = int(discord_id)
    print(f"✅ Заявка в модерацию успешно отправлена! ID сообщения: {message.id}")
    return {"status": "success"}

if __name__ == "__main__":
    import uvicorn
    print("🚀 Запуск исправленной версии...")
    uvicorn.run(app, host="0.0.0.0", port=8000)