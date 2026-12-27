import os
import random
import threading
import time
import asyncio
import hmac
import requests
import discord
from discord import app_commands
from discord.ext import commands
from flask import (
    Flask,
    render_template,
    render_template_string,
    request,
    redirect,
    url_for,
    jsonify
)
from supabase import create_client, Client

OWNER_ID = 1327939431608483895

DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN", "").strip()
DISCORD_CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().strip('"').strip("'")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip().strip('"').strip("'")

RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "").strip()
FLASK_SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "").strip()

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY.")

if not DISCORD_TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN.")

if not DASHBOARD_PASSWORD:
    raise RuntimeError("Missing DASHBOARD_PASSWORD.")

if not FLASK_SECRET_KEY:
    raise RuntimeError("Missing FLASK_SECRET_KEY.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

JOBS_LIST = {
    "beggar": {
        "salary_min": 10,
        "salary_max": 40,
        "cooldown": 30,
        "description": "Beg strangers for spare change on the street corner."
    },
    "gamer": {
        "salary_min": 50,
        "salary_max": 150,
        "cooldown": 60,
        "description": "Stream games and build a digital fanbase."
    },
    "developer": {
        "salary_min": 150,
        "salary_max": 450,
        "cooldown": 120,
        "description": "Write cloud systems and custom Discord bots."
    }
}

CAR_CATALOG = {
    "starter kart": {
        "name": "Starter Kart",
        "rarity": "COMMON",
        "color": "#95a5a6",
        "top_speed": 145,
        "accel": 8.9,
        "handling": 65,
        "braking": 60,
        "hp": 110,
        "drivetrain": "RWD",
        "weight": 680,
        "flag": "🇯🇵",
        "emoji": "🛺"
    },
    "honda civic type r": {
        "name": "Honda Civic Type R",
        "rarity": "UNCOMMON",
        "color": "#2ecc71",
        "top_speed": 225,
        "accel": 5.4,
        "handling": 78,
        "braking": 76,
        "hp": 315,
        "drivetrain": "FWD",
        "weight": 1430,
        "flag": "🇯🇵",
        "emoji": "🚗"
    },
    "bmw m4": {
        "name": "BMW M4",
        "rarity": "RARE",
        "color": "#3498db",
        "top_speed": 252,
        "accel": 4.1,
        "handling": 84,
        "braking": 82,
        "hp": 625,
        "drivetrain": "RWD",
        "weight": 1575,
        "flag": "🇩🇪",
        "emoji": "🚙"
    },
    "nissan gt-r": {
        "name": "Nissan GT-R",
        "rarity": "EPIC",
        "color": "#9b59b6",
        "top_speed": 315,
        "accel": 2.9,
        "handling": 90,
        "braking": 88,
        "hp": 710,
        "drivetrain": "AWD",
        "weight": 1752,
        "flag": "🇯🇵",
        "emoji": "🏎️"
    },
    "bugatti chiron": {
        "name": "Bugatti Chiron",
        "rarity": "LEGENDARY",
        "color": "#f1c40f",
        "top_speed": 420,
        "accel": 2.4,
        "handling": 95,
        "braking": 96,
        "hp": 1500,
        "drivetrain": "AWD",
        "weight": 1995,
        "flag": "🇫🇷",
        "emoji": "🚀"
    }
}

FISH_CATALOG = [
    {"name": "Old Boot", "emoji": "🥾", "value": 5, "weight": 20},
    {"name": "Sardine", "emoji": "🐟", "value": 25, "weight": 35},
    {"name": "Clownfish", "emoji": "🐠", "value": 60, "weight": 25},
    {"name": "Pufferfish", "emoji": "🐡", "value": 120, "weight": 12},
    {"name": "Shark", "emoji": "🦈", "value": 350, "weight": 6},
    {"name": "Golden Whale", "emoji": "🐋", "value": 1000, "weight": 2}
]

FISH_NAMES = {fish["name"].lower() for fish in FISH_CATALOG}
FISH_COOLDOWNS = {}

FOOD_CATALOG = {
    "burger": {
        "name": "Burger",
        "emoji": "🍔",
        "message": "You ate a juicy Burger! Delicious!"
    },
    "pizza": {
        "name": "Pizza",
        "emoji": "🍕",
        "message": "You ate a hot slice of Pizza!"
    },
    "apple": {
        "name": "Apple",
        "emoji": "🍎",
        "message": "You crunched on a fresh Apple!"
    },
    "sushi": {
        "name": "Sushi",
        "emoji": "🍣",
        "message": "You enjoyed a fresh roll of Sushi!"
    },
    "donut": {
        "name": "Donut",
        "emoji": "🍩",
        "message": "You ate a sweet glazed Donut!"
    }
}

FOOD_NAMES = set(FOOD_CATALOG.keys())
RPG_COOLDOWNS = {}

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY


@app.after_request
def allow_discord_iframe(response):
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' https://discord.com https://*.discord.com "
        "https://*.discordsays.com;"
    )
    response.headers.pop("X-Frame-Options", None)
    return response


def is_owner(user_id):
    try:
        return int(user_id) == OWNER_ID
    except (TypeError, ValueError):
        return False


def can_manage_money(interaction):
    if is_owner(interaction.user.id):
        return True

    if interaction.guild and isinstance(interaction.user, discord.Member):
        return interaction.user.guild_permissions.administrator

    return False


def get_profile(user_id):
    uid = str(user_id)

    result = (
        supabase.table("users")
        .select("*")
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )

    if not result.data:
        new_profile = {
            "user_id": uid,
            "wallet": 0,
            "bank": 0,
            "inventory": [],
            "job": "beggar",
            "last_work": 0
        }

        supabase.table("users").insert(new_profile).execute()
        return new_profile

    profile = result.data[0]

    if profile.get("job") not in JOBS_LIST:
        profile["job"] = "beggar"

    if profile.get("inventory") is None:
        profile["inventory"] = []

    return profile


def update_balance(user_id, wallet_change=0, bank_change=0, allow_owner=False):
    if is_owner(user_id) and not allow_owner:
        return

    profile = get_profile(user_id)

    new_wallet = max(
        0,
        int(profile.get("wallet") or 0) + int(wallet_change)
    )

    new_bank = max(
        0,
        int(profile.get("bank") or 0) + int(bank_change)
    )

    supabase.table("users").update({
        "wallet": new_wallet,
        "bank": new_bank
    }).eq("user_id", str(user_id)).execute()


def add_to_inventory(user_id, item_name):
    profile = get_profile(user_id)
    inventory = list(profile.get("inventory") or [])

    inventory.append(item_name)

    supabase.table("users").update({
        "inventory": inventory
    }).eq("user_id", str(user_id)).execute()


def remove_items_from_inventory(user_id, items_to_remove):
    profile = get_profile(user_id)
    inventory = list(profile.get("inventory") or [])

    for item in items_to_remove:
        if item in inventory:
            inventory.remove(item)

    supabase.table("users").update({
        "inventory": inventory
    }).eq("user_id", str(user_id)).execute()


def set_user_job(user_id, job_name):
    if job_name not in JOBS_LIST:
        raise ValueError("Unknown job.")

    get_profile(user_id)

    supabase.table("users").update({
        "job": job_name
    }).eq("user_id", str(user_id)).execute()


def update_work_timestamp(user_id):
    get_profile(user_id)

    supabase.table("users").update({
        "last_work": int(time.time())
    }).eq("user_id", str(user_id)).execute()


def get_shop_items():
    result = (
        supabase.table("shop")
        .select("*")
        .order("name")
        .execute()
    )

    return result.data or []


def get_car_specs(item_name, price=0):
    key = item_name.strip().lower()

    if key in FISH_NAMES or key in FOOD_NAMES:
        return None

    if key in CAR_CATALOG:
        return CAR_CATALOG[key]

    for catalog_key, car in CAR_CATALOG.items():
        if catalog_key in key or key in catalog_key:
            return car

    seed = sum(ord(char) for char in key)

    tiers = [
        ("COMMON", "#95a5a6", 170, 7.5, 68, 65, 180),
        ("UNCOMMON", "#2ecc71", 220, 5.5, 76, 74, 320),
        ("RARE", "#3498db", 265, 4.0, 84, 82, 550),
        ("EPIC", "#9b59b6", 320, 3.0, 90, 88, 780),
        ("LEGENDARY", "#f1c40f", 390, 2.4, 95, 94, 1200)
    ]

    if price >= 500000:
        tier = tiers[4]
    elif price >= 100000:
        tier = tiers[3]
    elif price >= 25000:
        tier = tiers[2]
    elif price >= 5000:
        tier = tiers[1]
    else:
        tier = tiers[0]

    rarity, color, speed, accel, handling, braking, hp = tier

    drivetrains = ["RWD", "AWD", "FWD"]

    return {
        "name": item_name.strip(),
        "rarity": rarity,
        "color": color,
        "top_speed": speed + (seed % 25),
        "accel": round(max(1.9, accel - ((seed % 6) * 0.1)), 1),
        "handling": min(99, handling + (seed % 5)),
        "braking": min(99, braking + (seed % 5)),
        "hp": hp + ((seed % 10) * 15),
        "drivetrain": drivetrains[seed % 3],
        "weight": 1150 + ((seed % 15) * 45),
        "flag": "🏁",
        "emoji": "🏎️"
    }


def get_user_cars(user_id):
    shop_items = get_shop_items()

    shop_price_map = {
        item["name"].strip().lower(): int(item.get("price") or 0)
        for item in shop_items
    }

    if is_owner(user_id):
        all_cars = list(CAR_CATALOG.values())
        seen = {car["name"].lower() for car in all_cars}

        for item in shop_items:
            name = item["name"].strip()
            key = name.lower()
            if (
                key not in seen
                and key not in FISH_NAMES
                and key not in FOOD_NAMES
            ):
                specs = get_car_specs(name, int(item.get("price") or 0))
                if specs:
                    all_cars.append(specs)
                    seen.add(key)

        return all_cars

    profile = get_profile(user_id)
    inventory = profile.get("inventory") or []
    owned = []
    seen = set()

    for item in inventory:
        key = str(item).strip().lower()
        if key in FISH_NAMES or key in FOOD_NAMES:
            continue

        specs = get_car_specs(item, shop_price_map.get(key, 0))
        if specs and specs["name"].lower() not in seen:
            owned.append(specs)
            seen.add(specs["name"].lower())

    if not owned:
        owned.append(CAR_CATALOG["starter kart"])

    return owned


def build_car_card_embed(car, index=0, total=1, owner_name=""):
    def bar(value, maximum):
        filled = max(1, min(10, round((value / maximum) * 10)))
        return "🟪" * filled + "⬛" * (10 - filled)

    accel_score = max(10, min(100, int((10.5 - car["accel"]) * 12)))

    embed = discord.Embed(
        title=f"{car['flag']} {car['name'].upper()} • [{car['rarity']}]",
        color=int(car["color"].replace("#", ""), 16),
    )
    embed.description = (
        f"⏱️ TOP SPEED: {car['top_speed']} KM/H\n"
        f"{bar(car['top_speed'], 430)}\n"
        f"🚀 ACCELERATION: {car['accel']}s (0-100)\n"
        f"{bar(accel_score, 100)}\n"
        f"🛞 HANDLING: {car['handling']}/100\n"
        f"{bar(car['handling'], 100)}\n"
        f"🛑 BRAKING: {car['braking']}/100\n"
        f"{bar(car['braking'], 100)}\n\n"
        f"🐎 HORSEPOWER: {car['hp']} HP | "
        f"⚙️ DRIVETRAIN: {car['drivetrain']} | "
        f"⚖️ WEIGHT: {car['weight']} KG"
    )
    prefix = f"{owner_name}'s Garage • " if owner_name else ""
    embed.set_footer(text=f"{prefix}Vehicle {index + 1} of {total}")
    return embed


class GarageSwipeView(discord.ui.View):
    def __init__(self, cars, user):
        super().__init__(timeout=120)
        self.cars = cars or [CAR_CATALOG["starter kart"]]
        self.user = user
        self.index = 0
        self._update_buttons()

    def _update_buttons(self):
        disabled = len(self.cars) <= 1
        self.prev_button.disabled = disabled
        self.next_button.disabled = disabled

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message(
                "❌ Open your own garage with /garage to swipe your cars!",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="◀️ Previous", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction, button):
        self.index = (self.index - 1) % len(self.cars)
        embed = build_car_card_embed(
            self.cars[self.index],
            self.index,
            len(self.cars),
            self.user.display_name,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Next ▶️", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction, button):
        self.index = (self.index + 1) % len(self.cars)
        embed = build_car_card_embed(
            self.cars[self.index],
            self.index,
            len(self.cars),
            self.user.display_name,
        )
        await interaction.response.edit_message(embed=embed, view=self)


DASHBOARD_HTML = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bot Shop Manager</title>
<style>
* { box-sizing: border-box; }
body {
  font-family: system-ui, sans-serif; background: #1e1f22; color: #f2f3f5;
  max-width: 720px; margin: 40px auto; padding: 0 20px;
}
h1, h2 { color: white; }
.card { background: #2b2d31; padding: 20px; border-radius: 10px; margin-bottom: 24px; }
form.add-form { display: flex; gap: 10px; flex-wrap: wrap; }
input { flex: 1; min-width: 140px; padding: 10px 12px; border-radius: 6px;
  border: 1px solid #3f4147; background: #1e1f22; color: white; }
button { padding: 10px 18px; border: 0; border-radius: 6px; font-weight: 600; cursor: pointer; }
.btn-add { background: #5865f2; color: white; }
.btn-remove { background: #da373c; color: white; }
.item-row { display: flex; justify-content: space-between; align-items: center;
  gap: 12px; padding: 12px 0; border-bottom: 1px solid #3f4147; }
.item-price { color: #2ecc71; font-weight: bold; margin-left: 8px; }
.small { color: #b5bac1; font-size: 13px; }
</style>
</head>
<body>
<h1>🛒 Discord Shop Manager</h1>
<div class="card">
  <h2>Add New Car / Food / Shop Item</h2>
  <form method="post" class="add-form">
    <input type="hidden" name="action" value="add">
    <input name="password" type="password" placeholder="Dashboard password" required>
    <input name="name" maxlength="80" placeholder="Item name" required>
    <input name="price" type="number" min="1" placeholder="Price" required>
    <button class="btn-add" type="submit">Add Item</button>
  </form>
  <p class="small">The dashboard password is required to make changes.</p>
</div>
<div class="card">
  <h2>Current Shop Items ({{ items|length }})</h2>
  {% if items %}
    {% for item in items %}
      <div class="item-row">
        <div>{{ item.name }} <span class="item-price">{{ "{:,}".format(item.price|int) }} coins</span></div>
        <form method="post">
          <input type="hidden" name="action" value="remove">
          <input type="hidden" name="password" placeholder="Password">
          <input type="hidden" name="item_name" value="{{ item.name }}">
          <button class="btn-remove" type="submit">Remove</button>
        </form>
      </div>
    {% endfor %}
  {% else %}
    <p>No items currently in the shop.</p>
  {% endif %}
</div>
</body>
</html>
"""


def dashboard_password_ok():
    supplied = (
        request.form.get("password")
        or request.form.get("dashboard_password")
        or ""
    )
    return hmac.compare_digest(supplied, DASHBOARD_PASSWORD)


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET" and request.args.get("frame_id"):
        return render_template("activity.html", client_id=DISCORD_CLIENT_ID)

    if request.method == "POST":
        if not dashboard_password_ok():
            return "Incorrect dashboard password.", 403

        action = request.form.get("action")
        if action == "add":
            name = request.form.get("name", "").strip()
            raw_price = request.form.get("price", "").strip()

            if not name or len(name) > 80 or not raw_price.isdigit() or int(raw_price) <= 0:
                return "Enter a valid item name and price.", 400

            existing = (
                supabase.table("shop")
                .select("name")
                .ilike("name", name)
                .limit(1)
                .execute()
            )
            if existing.data:
                return "An item with that name already exists.", 409

            supabase.table("shop").insert(
                {"name": name, "price": int(raw_price)}
            ).execute()

        elif action == "remove":
            item_name = request.form.get("item_name", "").strip()
            if item_name:
                (
                    supabase.table("shop")
                    .delete()
                    .eq("name", item_name)
                    .execute()
                )

        return redirect(url_for("index"))

    return render_template_string(DASHBOARD_HTML, items=get_shop_items())


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class EconomyBot(commands.Bot):
    async def setup_hook(self):
        print("[COMMAND SYNC] Checking existing Discord commands...", flush=True)
        try:
            remote_commands = await self.tree.fetch_commands()
            local_names = {command.name for command in self.tree.get_commands()}
            removed = 0

            for command in remote_commands:
                if getattr(discord.AppCommandType, "primary_entry_point", None) is not None and command.type == getattr(discord.AppCommandType, "primary_entry_point"):
                    print("[COMMAND CLEANUP] Activity Entry Point preserved.", flush=True)
                    continue
                if command.name not in local_names:
                    await self.http.delete_global_command(self.application_id, command.id)
                    removed += 1

            print(
                f"[COMMAND CLEANUP] Removed {removed} obsolete global commands.",
                flush=True,
            )
        except Exception as exc:
            print(
                f"[COMMAND CLEANUP WARNING] {type(exc).__name__}: {exc}",
                flush=True,
            )


bot = EconomyBot(command_prefix="!", intents=intents)


async def update_bot_status():
    try:
        server_count = len(bot.guilds)
        label = "server" if server_count == 1 else "servers"
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name=f"{server_count} {label} | /help",
            )
        )
    except Exception as exc:
        print(f"[STATUS ERROR] {type(exc).__name__}: {exc}", flush=True)


@bot.event
async def on_ready():
    print(
        f"[DISCORD READY] Logged in as {bot.user} (ID: {bot.user.id})",
        flush=True,
    )
    print(f"[DISCORD READY] Connected to {len(bot.guilds)} servers.", flush=True)
    await update_bot_status()


@bot.event
async def on_guild_join(guild):
    await update_bot_status()


@bot.event
async def on_guild_remove(guild):
    await update_bot_status()


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    is_dm = message.guild is None
    is_mentioned = bot.user is not None and bot.user in message.mentions

    print(
        f"[CHAT] Received message from {message.author} "
        f"(DM={is_dm}, mentioned={is_mentioned})",
        flush=True,
    )

    if is_dm or is_mentioned:
        if not GEMINI_API_KEY:
            print("[GEMINI ERROR] GEMINI_API_KEY is not configured.", flush=True)
            await message.reply(
                "AI chat is not configured yet. The bot owner needs to add GEMINI_API_KEY in Render."
            )
        else:
            prompt = message.content
            if bot.user is not None:
                prompt = prompt.replace(f"<@{bot.user.id}>", "")
                prompt = prompt.replace(f"<@!{bot.user.id}>", "")
            prompt = prompt.strip()

            if not prompt:
                await message.reply("Hello! What would you like to talk about?")
            else:
                async with message.channel.typing():
                    try:
                        # Discover models available to this API key. This avoids
                        # hard-coding a model that may no longer be available.
                        models_url = (
                            "https://generativelanguage.googleapis.com/v1beta/models"
                        )
                        models_response = await asyncio.to_thread(
                            requests.get,
                            models_url,
                            params={"key": GEMINI_API_KEY},
                            timeout=30,
                        )
                        print(
                            f"[GEMINI] Model-list HTTP {models_response.status_code}",
                            flush=True,
                        )
                        models_response.raise_for_status()
                        models_data = models_response.json()
                        available_models = [
                            model for model in models_data.get("models", [])
                            if "generateContent" in model.get(
                                "supportedGenerationMethods", []
                            )
                        ]

                        # Prefer Flash models, but accept another supported
                        # generateContent model if no Flash model is listed.
                        available_models.sort(
                            key=lambda model: (
                                "flash" not in model.get("name", "").lower(),
                                model.get("name", ""),
                            )
                        )
                        if not available_models:
                            raise RuntimeError(
                                "This Gemini API key has no models supporting "
                                "generateContent. Check the key and API access."
                            )

                        model_name = available_models[0]["name"]
                        url = (
                            "https://generativelanguage.googleapis.com/v1beta/"
                            f"{model_name}:generateContent"
                        )
                        payload = {
                            "contents": [{"parts": [{"text": prompt}]}]
                        }
                        response = await asyncio.to_thread(
                            requests.post,
                            url,
                            params={"key": GEMINI_API_KEY},
                            json=payload,
                            timeout=45,
                        )
                        print(
                            f"[GEMINI] Model={model_name}; HTTP "
                            f"{response.status_code}: {response.text[:500]}",
                            flush=True,
                        )
                        response.raise_for_status()
                        data = response.json()
                        candidates = data.get("candidates") or []
                        reply = ""
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            reply = "\n".join(
                                part.get("text", "")
                                for part in parts
                                if part.get("text")
                            ).strip()

                        if not reply:
                            print(f"[GEMINI ERROR] Empty response: {data}", flush=True)
                            await message.reply(
                                "The AI did not return a reply. Please try again."
                            )
                        else:
                            # Discord messages have a 2000-character limit.
                            for offset in range(0, len(reply), 1900):
                                await message.reply(reply[offset:offset + 1900])
                    except requests.HTTPError as exc:
                        status = exc.response.status_code if exc.response is not None else "unknown"
                        body = exc.response.text[:500] if exc.response is not None else str(exc)
                        print(
                            f"[GEMINI HTTP ERROR] status={status}; body={body}",
                            flush=True,
                        )
                        await message.reply(
                            f"The AI service returned an error (HTTP {status}). Check the Gemini API key, API access, and the [GEMINI] details in Render logs."
                        )
                    except Exception as exc:
                        print(
                            f"[GEMINI ERROR] {type(exc).__name__}: {exc}",
                            flush=True,
                        )
                        await message.reply(
                            "I received your message, but the AI connection failed. Check the Render logs."
                        )

    await bot.process_commands(message)


@bot.command(name="remove", aliases=["remvoe"])
async def remove_commands(ctx):
    if not is_owner(ctx.author.id):
        await ctx.send("❌ You are not allowed to use this command.")
        return
    if ctx.guild is None:
        await ctx.send("Run this command inside a server.")
        return

    try:
        await ctx.send(
            "🧹 Cleaning old commands while preserving the Activity Entry Point..."
        )
        remote_commands = await bot.tree.fetch_commands()
        local_names = {command.name for command in bot.tree.get_commands()}
        removed_global = 0

        for command in remote_commands:
            if getattr(discord.AppCommandType, "primary_entry_point", None) is not None and command.type == getattr(discord.AppCommandType, "primary_entry_point"):
                continue
            if command.name not in local_names:
                await bot.http.delete_global_command(bot.application_id, command.id)
                removed_global += 1

        bot.tree.clear_commands(guild=ctx.guild)
        bot.tree.copy_global_to(guild=ctx.guild)
        synced = await bot.tree.sync(guild=ctx.guild)

        await ctx.send(
            f"🧹 Command cleanup complete!\n\n"
            f"🗑️ Removed obsolete global commands: {removed_global}\n"
            f"✅ Updated server commands: {len(synced)}\n"
            f"🎮 Activity Entry Point preserved.\n\n"
            f"Refresh Discord using Ctrl + R."
        )
    except Exception as exc:
        await ctx.send(f"❌ Cleanup failed: {type(exc).__name__}: {exc}")


@bot.command(name="sync")
async def sync_commands(ctx):
    if not is_owner(ctx.author.id):
        return
    if ctx.guild is None:
        await ctx.send("Run this command inside a server.")
        return

    try:
        bot.tree.clear_commands(guild=ctx.guild)
        bot.tree.copy_global_to(guild=ctx.guild)
        synced = await bot.tree.sync(guild=ctx.guild)
        await ctx.send(
            f"⚡ Synced {len(synced)} commands to {ctx.guild.name}!\n"
            "Refresh Discord using Ctrl + R."
        )
    except Exception as exc:
        await ctx.send(f"❌ Sync failed: {type(exc).__name__}: {exc}")


@bot.tree.command(name="help", description="Show available bot commands")
async def help_command(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🤖 Bot Commands & AI Chat",
        description=(
            "💬 AI Chat: Send me a DM or @mention me in any channel to chat!\n"
            "🛠️ Admin Prefix Commands: `!sync` | `!remove`\n"
            "🚗 Garage: use the garage feature from the bot's other command module."
        ),
        color=0x5865F2,
    )
    await interaction.response.send_message(embed=embed)


def run_flask():
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, use_reloader=False)


if __name__ == "__main__":
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    bot.run(DISCORD_TOKEN)
