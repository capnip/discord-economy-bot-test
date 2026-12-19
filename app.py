
import os
import random
import threading
import time
import asyncio
import hmac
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


# ============================================================
# CONFIGURATION
# ============================================================

OWNER_ID = 1327939431608483895

DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN", "").strip()
DISCORD_CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET", "").strip()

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


# ============================================================
# JOBS
# ============================================================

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


# ============================================================
# CAR CATALOG
# ============================================================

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


# ============================================================
# FISH AND FOOD
# ============================================================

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


# ============================================================
# FLASK
# ============================================================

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


# ============================================================
# HELPER FUNCTIONS
# ============================================================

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


# ============================================================
# CAR FUNCTIONS
# ============================================================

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

            if key not in seen and key not in FISH_NAMES and key not in FOOD_NAMES:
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
        key = item.strip().lower()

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

    accel_score = max(
        10,
        min(100, int((10.5 - car["accel"]) * 12))
    )

    embed = discord.Embed(
        title=f"{car['flag']} {car['name'].upper()} • [{car['rarity']}]",
        color=int(car["color"].replace("#", ""), 16)
    )

    embed.description = (
        f"⏱️ **TOP SPEED:** `{car['top_speed']} KM/H`\n"
        f"{bar(car['top_speed'], 430)}\n"
        f"🚀 **ACCELERATION:** `{car['accel']}s (0-100)`\n"
        f"{bar(accel_score, 100)}\n"
        f"🛞 **HANDLING:** {car['handling']}/100\n"
        f"{bar(car['handling'], 100)}\n"
        f"🛑 **BRAKING:** {car['braking']}/100\n"
        f"{bar(car['braking'], 100)}\n\n"
        f"🐎 **HORSEPOWER:** {car['hp']} HP | "
        f"⚙️ **DRIVETRAIN:** {car['drivetrain']} | "
        f"⚖️ **WEIGHT:** {car['weight']} KG"
    )

    prefix = f"{owner_name}'s Garage • " if owner_name else ""
    embed.set_footer(text=f"{prefix}Vehicle {index + 1} of {total}")

    return embed


# ============================================================
# GARAGE SWIPE VIEW
# ============================================================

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
                ephemeral=True
            )
            return False

        return True

    @discord.ui.button(
        label="◀️ Previous",
        style=discord.ButtonStyle.secondary
    )
    async def prev_button(self, interaction, button):
        self.index = (self.index - 1) % len(self.cars)

        embed = build_car_card_embed(
            self.cars[self.index],
            self.index,
            len(self.cars),
            self.user.display_name
        )

        await interaction.response.edit_message(
            embed=embed,
            view=self
        )

    @discord.ui.button(
        label="Next ▶️",
        style=discord.ButtonStyle.primary
    )
    async def next_button(self, interaction, button):
        self.index = (self.index + 1) % len(self.cars)

        embed = build_car_card_embed(
            self.cars[self.index],
            self.index,
            len(self.cars),
            self.user.display_name
        )

        await interaction.response.edit_message(
            embed=embed,
            view=self
        )


# ============================================================
# SHOP DASHBOARD
# ============================================================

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
    font-family: system-ui, sans-serif;
    background: #1e1f22;
    color: #f2f3f5;
    max-width: 720px;
    margin: 40px auto;
    padding: 0 20px;
}
h1, h2 { color: white; }
.card {
    background: #2b2d31;
    padding: 20px;
    border-radius: 10px;
    margin-bottom: 24px;
}
form.add-form {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}
input {
    flex: 1;
    min-width: 140px;
    padding: 10px 12px;
    border-radius: 6px;
    border: 1px solid #3f4147;
    background: #1e1f22;
    color: white;
}
button {
    padding: 10px 18px;
    border: 0;
    border-radius: 6px;
    font-weight: 600;
    cursor: pointer;
}
.btn-add { background: #5865f2; color: white; }
.btn-remove { background: #da373c; color: white; }
.item-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 12px 0;
    border-bottom: 1px solid #3f4147;
}
.item-price {
    color: #2ecc71;
    font-weight: bold;
    margin-left: 8px;
}
.small { color: #b5bac1; font-size: 13px; }
</style>
</head>
<body>

<h1>🛒 Discord Shop Manager</h1>

<div class="card">
<h2>Add New Car / Food / Shop Item</h2>

<form class="add-form" method="post">
<input type="hidden" name="action" value="add">
<input type="password" name="password"
       placeholder="Dashboard password" required>
<input type="text" name="name"
       placeholder="Item name" maxlength="80" required>
<input type="number" name="price"
       placeholder="Price" min="1" required>
<button class="btn-add" type="submit">Add Item</button>
</form>

<p class="small">
The dashboard password is required to make changes.
</p>
</div>

<div class="card">
<h2>Current Shop Items ({{ items|length }})</h2>

{% if items %}
    {% for item in items %}
    <div class="item-row">
        <div>
            {{ item.name }}
            <span class="item-price">
                {{ "{:,}".format(item.price|int) }} coins
            </span>
        </div>

        <form method="post">
            <input type="hidden" name="action" value="remove">
            <input type="hidden" name="item_name" value="{{ item.name }}">
            <input type="password" name="password"
                   placeholder="Password" required>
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
        return render_template(
            "activity.html",
            client_id=DISCORD_CLIENT_ID
        )

    if request.method == "POST":

        if not dashboard_password_ok():
            return "Incorrect dashboard password.", 403

        action = request.form.get("action")

        if action == "add":

            name = request.form.get("name", "").strip()
            raw_price = request.form.get("price", "").strip()

            if (
                not name
                or len(name) > 80
                or not raw_price.isdigit()
                or int(raw_price) <= 0
            ):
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

            supabase.table("shop").insert({
                "name": name,
                "price": int(raw_price)
            }).execute()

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

    items = get_shop_items()

    return render_template_string(
        DASHBOARD_HTML,
        items=items
    )


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


# ============================================================
# DISCORD BOT
# ============================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class EconomyBot(commands.Bot):

    async def setup_hook(self):

        print(
            "[COMMAND SYNC] Checking existing Discord commands...",
            flush=True
        )

        try:
            remote_commands = await self.tree.fetch_commands()

            local_names = {
                command.name
                for command in self.tree.get_commands()
            }

            removed = 0

            for command in remote_commands:

                # Preserve Discord Activity Entry Point.
                if command.type == discord.AppCommandType.primary_entry_point:
                    print(
                        "[COMMAND CLEANUP] Activity Entry Point preserved.",
                        flush=True
                    )
                    continue

                # Remove obsolete global commands individually.
                if command.name not in local_names:

                    await self.http.delete_global_command(
                        self.application_id,
                        command.id
                    )

                    removed += 1

            print(
                f"[COMMAND CLEANUP] Removed {removed} obsolete global commands.",
                flush=True
            )

        except Exception as exc:
            print(
                f"[COMMAND CLEANUP WARNING] "
                f"{type(exc).__name__}: {exc}",
                flush=True
            )


bot = EconomyBot(
    command_prefix="!",
    intents=intents
)


# ============================================================
# BOT STATUS
# ============================================================

async def update_bot_status():

    try:
        server_count = len(bot.guilds)

        label = "server" if server_count == 1 else "servers"

        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name=f"{server_count} {label} | /help"
            )
        )

    except Exception as exc:
        print(
            f"[STATUS ERROR] {type(exc).__name__}: {exc}",
            flush=True
        )


@bot.event
async def on_ready():

    print(
        f"[DISCORD READY] Logged in as {bot.user} "
        f"(ID: {bot.user.id})",
        flush=True
    )

    print(
        f"[DISCORD READY] Connected to {len(bot.guilds)} servers.",
        flush=True
    )

    await update_bot_status()


@bot.event
async def on_guild_join(guild):
    await update_bot_status()


@bot.event
async def on_guild_remove(guild):
    await update_bot_status()


# ============================================================
# PREFIX COMMAND: REMOVE OLD COMMANDS
# ============================================================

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

        local_names = {
            command.name
            for command in bot.tree.get_commands()
        }

        removed_global = 0

        for command in remote_commands:

            if command.type == discord.AppCommandType.primary_entry_point:
                continue

            if command.name not in local_names:

                await bot.http.delete_global_command(
                    bot.application_id,
                    command.id
                )

                removed_global += 1

        # Refresh this server's commands.
        bot.tree.clear_commands(guild=ctx.guild)
        bot.tree.copy_global_to(guild=ctx.guild)

        synced = await bot.tree.sync(guild=ctx.guild)

        await ctx.send(
            f"🧹 **Command cleanup complete!**\n\n"
            f"🗑️ Removed obsolete global commands: {removed_global}\n"
            f"✅ Updated server commands: {len(synced)}\n"
            f"🎮 Activity Entry Point preserved.\n\n"
            f"Refresh Discord using Ctrl + R."
        )

    except Exception as exc:

        await ctx.send(
            f"❌ Cleanup failed: {type(exc).__name__}: {exc}"
        )


# ============================================================
# PREFIX COMMAND: SYNC
# ============================================================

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
            f"⚡ Synced **{len(synced)} commands** "
            f"to **{ctx.guild.name}**!\n"
            f"Refresh Discord using Ctrl + R."
        )

    except Exception as exc:

        await ctx.send(
            f"❌ Sync failed: {type(exc).__name__}: {exc}"
        )


# ============================================================
# /HELP
# ============================================================

@bot.tree.command(
    name="help",
    description="Show all available bot commands"
)
async def help_command(interaction):

    slash_commands = sorted(
        bot.tree.get_commands(),
        key=lambda command: command.name
    )

    prefix_commands = sorted(
        bot.commands,
        key=lambda command: command.name
    )

    slash_lines = [
        f"`/{command.name}` — {command.description or 'No description'}"
        for command in slash_commands
    ]

    prefix_lines = [
        f"`!{command.name}`"
        for command in prefix_commands
    ]

    embed = discord.Embed(
        title="📖 Bot Help & Commands",
        color=0x5865F2
    )

    embed.add_field(
        name="Slash Commands",
        value="\n".join(slash_lines)[:1024] or "No slash commands registered.",
        inline=False
    )

    embed.add_field(
        name="Prefix Commands",
        value="\n".join(prefix_lines)[:1024] or "No prefix commands registered.",
        inline=False
    )

    embed.set_footer(
        text=f"Serving {len(bot.guilds)} servers"
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


# ============================================================
# /FISH
# ============================================================

@bot.tree.command(
    name="fish",
    description="Cast your line and catch a fish (1 min cooldown)"
)
async def fish(interaction):

    user_id = interaction.user.id
    now = time.time()
    cooldown = 60

    last_used = FISH_COOLDOWNS.get(user_id, 0)

    if not is_owner(user_id) and now - last_used < cooldown:

        remaining = int(cooldown - (now - last_used))

        await interaction.response.send_message(
            f"⏳ Wait {remaining}s before fishing again.",
            ephemeral=True
        )
        return

    FISH_COOLDOWNS[user_id] = now

    caught = random.choices(
        FISH_CATALOG,
        weights=[item["weight"] for item in FISH_CATALOG],
        k=1
    )[0]

    await interaction.response.defer()

    await asyncio.to_thread(
        add_to_inventory,
        user_id,
        caught["name"]
    )

    embed = discord.Embed(
        title="🎣 Fishing Trip",
        description=(
            f"You caught {caught['emoji']} **{caught['name']}**!\n"
            f"💰 Estimated Value: {caught['value']} coins\n\n"
            "Use /sellfish to sell your catch!"
        ),
        color=0x1ABC9C
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /SELLFISH
# ============================================================

@bot.tree.command(
    name="sellfish",
    description="Sell all the fish in your inventory for coins"
)
async def sellfish(interaction):

    await interaction.response.defer()

    user_id = interaction.user.id

    profile = await asyncio.to_thread(
        get_profile,
        user_id
    )

    inventory = profile.get("inventory") or []

    price_map = {
        item["name"]: item["value"]
        for item in FISH_CATALOG
    }

    emoji_map = {
        item["name"]: item["emoji"]
        for item in FISH_CATALOG
    }

    fish_to_sell = [
        item for item in inventory
        if item in price_map
    ]

    if not fish_to_sell:

        await interaction.followup.send(
            "🪣 You don't have any fish! Use /fish first.",
            ephemeral=True
        )
        return

    total_earned = sum(
        price_map[name]
        for name in fish_to_sell
    )

    await asyncio.to_thread(
        remove_items_from_inventory,
        user_id,
        fish_to_sell
    )

    await asyncio.to_thread(
        update_balance,
        user_id,
        total_earned,
        0
    )

    summary_lines = []

    for fish_name in sorted(set(fish_to_sell)):

        count = fish_to_sell.count(fish_name)
        subtotal = count * price_map[fish_name]

        summary_lines.append(
            f"{emoji_map[fish_name]} {count}x {fish_name} — "
            f"{subtotal:,} coins"
        )

    embed = discord.Embed(
        title="💰 Fish Market",
        description=(
            "\n".join(summary_lines)
            + f"\n\nTotal Earned: {total_earned:,} coins!"
        ),
        color=0x2ECC71
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /EAT
# ============================================================

@bot.tree.command(
    name="eat",
    description="Eat a food item from your inventory"
)
async def eat(interaction, food_name: str):

    await interaction.response.defer()

    user_id = interaction.user.id
    key = food_name.strip().lower()

    if key not in FOOD_CATALOG:

        await interaction.followup.send(
            "❌ You can only eat food items! Cars and fish are not edible.",
            ephemeral=True
        )
        return

    food_info = FOOD_CATALOG[key]

    profile = await asyncio.to_thread(
        get_profile,
        user_id
    )

    inventory = profile.get("inventory") or []

    matched_item = next(
        (
            item for item in inventory
            if item.strip().lower() == key
        ),
        None
    )

    if not matched_item:

        await interaction.followup.send(
            f"🍽️ You don't have {food_info['name']} in your inventory!",
            ephemeral=True
        )
        return

    await asyncio.to_thread(
        remove_items_from_inventory,
        user_id,
        [matched_item]
    )

    embed = discord.Embed(
        title=f"{food_info['emoji']} Meal Time!",
        description=food_info["message"],
        color=0xE67E22
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /BAL
# ============================================================

@bot.tree.command(
    name="bal",
    description="Check your wallet, bank, and net worth"
)
async def balance(
    interaction,
    member: discord.Member = None
):

    target = member or interaction.user

    if is_owner(target.id):

        embed = discord.Embed(
            title=f"🏦 {target.display_name}'s Financial Portfolio",
            color=0xF1C40F
        )

        embed.add_field(
            name="👛 Wallet",
            value="∞ coins",
            inline=True
        )

        embed.add_field(
            name="🏛️ Bank",
            value="∞ coins",
            inline=True
        )

        embed.add_field(
            name="📊 Net Worth",
            value="∞ coins",
            inline=False
        )

        await interaction.response.send_message(embed=embed)
        return

    await interaction.response.defer()

    profile = await asyncio.to_thread(
        get_profile,
        target.id
    )

    wallet = int(profile.get("wallet") or 0)
    bank = int(profile.get("bank") or 0)

    embed = discord.Embed(
        title=f"🏦 {target.display_name}'s Financial Portfolio",
        color=0xF1C40F
    )

    embed.add_field(
        name="👛 Wallet",
        value=f"{wallet:,} coins",
        inline=True
    )

    embed.add_field(
        name="🏛️ Bank",
        value=f"{bank:,} coins",
        inline=True
    )

    embed.add_field(
        name="📊 Net Worth",
        value=f"{wallet + bank:,} coins",
        inline=False
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /LB
# ============================================================

@bot.tree.command(
    name="lb",
    description="Show the richest members on this server"
)
async def lb(interaction):

    if interaction.guild is None:

        await interaction.response.send_message(
            "❌ This command only works inside a server.",
            ephemeral=True
        )
        return

    await interaction.response.defer()

    result = await asyncio.to_thread(
        lambda: supabase.table("users")
        .select("user_id, wallet, bank")
        .execute()
    )

    leaderboard_data = []

    for user_row in result.data or []:

        raw_uid = str(
            user_row.get("user_id") or ""
        ).strip()

        if not raw_uid.isdigit():
            continue

        uid = int(raw_uid)

        if is_owner(uid):
            continue

        member_obj = interaction.guild.get_member(uid)

        if member_obj is None:

            try:
                member_obj = await interaction.guild.fetch_member(uid)

            except (discord.NotFound, discord.HTTPException):
                continue

        total = (
            int(user_row.get("wallet") or 0)
            + int(user_row.get("bank") or 0)
        )

        leaderboard_data.append(
            (member_obj.display_name, total)
        )

    leaderboard_data.sort(
        key=lambda row: row[1],
        reverse=True
    )

    top_users = leaderboard_data[:10]

    if not top_users:

        await interaction.followup.send(
            "📉 No server members found on the leaderboard."
        )
        return

    medals = {
        1: "🥇",
        2: "🥈",
        3: "🥉"
    }

    lines = []

    for position, (name, total) in enumerate(top_users, start=1):

        rank = medals.get(position, f"#{position}")

        lines.append(
            f"{rank} **{name}** — {total:,} coins"
        )

    embed = discord.Embed(
        title=f"🏆 Richest Members — {interaction.guild.name}",
        description="\n".join(lines),
        color=0xF1C40F
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /WORK
# ============================================================

@bot.tree.command(
    name="work",
    description="Work your current job to earn coins"
)
async def work(interaction):

    await interaction.response.defer()

    user_id = interaction.user.id

    profile = await asyncio.to_thread(
        get_profile,
        user_id
    )

    job_name = profile.get("job", "beggar")
    job_info = JOBS_LIST[job_name]

    now = int(time.time())
    last_work = int(profile.get("last_work") or 0)

    cooldown = job_info["cooldown"]

    if not is_owner(user_id) and now - last_work < cooldown:

        remaining = cooldown - (now - last_work)

        await interaction.followup.send(
            f"⏳ Wait {remaining}s before working again.",
            ephemeral=True
        )
        return

    earnings = random.randint(
        job_info["salary_min"],
        job_info["salary_max"]
    )

    await asyncio.to_thread(
        update_balance,
        user_id,
        earnings,
        0
    )

    await asyncio.to_thread(
        update_work_timestamp,
        user_id
    )

    embed = discord.Embed(
        title=f"💼 Shift Complete ({job_name.title()})",
        description=(
            f"{job_info['description']}\n\n"
            f"You earned {earnings:,} coins!"
        ),
        color=0x2ECC71
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /JOB
# ============================================================

@bot.tree.command(
    name="job",
    description="Choose a job"
)
@app_commands.choices(role=[
    app_commands.Choice(
        name="Beggar (10-40 coins | 30s)",
        value="beggar"
    ),
    app_commands.Choice(
        name="Gamer (50-150 coins | 60s)",
        value="gamer"
    ),
    app_commands.Choice(
        name="Developer (150-450 coins | 120s)",
        value="developer"
    )
])
async def job(interaction, role: app_commands.Choice[str]):

    await interaction.response.defer(ephemeral=True)

    await asyncio.to_thread(
        set_user_job,
        interaction.user.id,
        role.value
    )

    await interaction.followup.send(
        f"✅ You are now employed as a {role.value.title()}!",
        ephemeral=True
    )


# ============================================================
# /DEPOSIT
# ============================================================

@bot.tree.command(
    name="deposit",
    description="Deposit coins from your wallet into your bank"
)
async def deposit(interaction, amount: int):

    if amount <= 0:

        await interaction.response.send_message(
            "❌ Enter an amount greater than 0.",
            ephemeral=True
        )
        return

    await interaction.response.defer()

    if is_owner(interaction.user.id):

        await interaction.followup.send(
            f"🏦 Deposited {amount:,} coins into your bank!"
        )
        return

    profile = await asyncio.to_thread(
        get_profile,
        interaction.user.id
    )

    if int(profile.get("wallet") or 0) < amount:

        await interaction.followup.send(
            "❌ You don't have enough coins in your wallet.",
            ephemeral=True
        )
        return

    await asyncio.to_thread(
        update_balance,
        interaction.user.id,
        -amount,
        amount
    )

    await interaction.followup.send(
        f"🏦 Deposited {amount:,} coins into your bank!"
    )


# ============================================================
# /WITHDRAW
# ============================================================

@bot.tree.command(
    name="withdraw",
    description="Withdraw coins from your bank to your wallet"
)
async def withdraw(interaction, amount: int):

    if amount <= 0:

        await interaction.response.send_message(
            "❌ Enter an amount greater than 0.",
            ephemeral=True
        )
        return

    await interaction.response.defer()

    if is_owner(interaction.user.id):

        await interaction.followup.send(
            f"💵 Withdrew {amount:,} coins into your wallet!"
        )
        return

    profile = await asyncio.to_thread(
        get_profile,
        interaction.user.id
    )

    if int(profile.get("bank") or 0) < amount:

        await interaction.followup.send(
            "❌ You don't have enough coins in your bank.",
            ephemeral=True
        )
        return

    await asyncio.to_thread(
        update_balance,
        interaction.user.id,
        amount,
        -amount
    )

    await interaction.followup.send(
        f"💵 Withdrew {amount:,} coins into your wallet!"
    )


# ============================================================
# /INVENTORY
# ============================================================

@bot.tree.command(
    name="inventory",
    description="View your items, food, and caught fish"
)
async def inventory(interaction):

    await interaction.response.defer()

    profile = await asyncio.to_thread(
        get_profile,
        interaction.user.id
    )

    inv = profile.get("inventory") or []

    if not inv:

        await interaction.followup.send(
            "🎒 Your inventory is empty.",
            ephemeral=True
        )
        return

    emoji_map = {
        item["name"].lower(): item["emoji"]
        for item in FISH_CATALOG
    }

    for key, food in FOOD_CATALOG.items():
        emoji_map[key] = food["emoji"]

    lines = []

    for item in sorted(set(inv)):

        count = inv.count(item)

        prefix = emoji_map.get(
            item.strip().lower(),
            "🏎️"
        )

        lines.append(
            f"{prefix} {item} x{count}"
        )

    embed = discord.Embed(
        title=f"🎒 {interaction.user.display_name}'s Inventory",
        description="\n".join(lines),
        color=0x9B59B6
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# /SHOP
# ============================================================

@bot.tree.command(
    name="shop",
    description="View cars, food, and items available to buy"
)
async def shop(interaction):

    await interaction.response.defer()

    items = await asyncio.to_thread(
        get_shop_items
    )

    if not items:

        await interaction.followup.send(
            "🏪 The shop is currently empty.",
            ephemeral=True
        )
        return

    sections = []

    for item in sorted(
        items,
        key=lambda row: row.get("name", "").lower()
    ):

        name = str(
            item.get("name") or "Unknown item"
        ).strip()

        key = name.lower()
        price = int(item.get("price") or 0)

        if key in FOOD_CATALOG or key in FISH_NAMES:

            sections.append(
                f"**{name}** — {price:,} coins\n"
                "Use `/buy` to purchase this item."
            )

        else:

            car = get_car_specs(name, price)

            if car:

                sections.append(
                    f"**{name}** — {price:,} coins\n"
                    f"[{car['rarity']}] "
                    f"{car['top_speed']} KM/H | "
                    f"{car['hp']} HP. "
                    "Use `/buy` to purchase this car."
                )

            else:

                sections.append(
                    f"**{name}** — {price:,} coins\n"
                    "Use `/buy` to purchase this item."
                )

    pages = []
    current = ""

    for section in sections:

        candidate = (
            section
            if not current
            else current + "\n\n" + section
        )

        if len(candidate) > 3900:

            if current:
                pages.append(current)

            current = section

        else:
            current = candidate

    if current:
        pages.append(current)

    for page_number, description in enumerate(pages, start=1):

        embed = discord.Embed(
            title="🛒 Item & Car Dealership",
            description=description,
            color=0x2ECC71
        )

        if len(pages) > 1:

            embed.set_footer(
                text=f"Page {page_number}/{len(pages)} • Use /buy to purchase"
            )

        await interaction.followup.send(embed=embed)


# ============================================================
# /BUY
# ============================================================

@bot.tree.command(
    name="buy",
    description="Buy an item from the shop"
)
async def buy(interaction, item_name: str):

    await interaction.response.defer()

    items = await asyncio.to_thread(
        get_shop_items
    )

    match = next(
        (
            item for item in items
            if item["name"].lower() == item_name.strip().lower()
        ),
        None
    )

    if not match:

        await interaction.followup.send(
            "❌ Item not found in the shop.",
            ephemeral=True
        )
        return

    user_id = interaction.user.id
    price = int(match["price"])

    if not is_owner(user_id):

        profile = await asyncio.to_thread(
            get_profile,
            user_id
        )

        if int(profile.get("wallet") or 0) < price:

            await interaction.followup.send(
                f"❌ You need {price:,} coins to buy {match['name']}.",
                ephemeral=True
            )
            return

        await asyncio.to_thread(
            update_balance,
            user_id,
            -price,
            0
        )

        await asyncio.to_thread(
            update_balance,
            OWNER_ID,
            price,
            0,
            True
        )

    await asyncio.to_thread(
        add_to_inventory,
        user_id,
        match["name"]
    )

    key = match["name"].strip().lower()

    destination = (
        "your inventory! Use /eat to eat it!"
        if key in FOOD_NAMES
        else "your /garage!"
    )

    await interaction.followup.send(
        f"🎉 You bought {match['name']} for {price:,} coins! "
        f"It has been added to {destination}"
    )


# ============================================================
# /GARAGE
# ============================================================

@bot.tree.command(
    name="garage",
    description="Swipe through all your owned cars and cards"
)
async def garage(interaction):

    await interaction.response.defer()

    cars = await asyncio.to_thread(
        get_user_cars,
        interaction.user.id
    )

    if not cars:
        cars = [CAR_CATALOG["starter kart"]]

    embed = build_car_card_embed(
        cars[0],
        0,
        len(cars),
        interaction.user.display_name
    )

    view = GarageSwipeView(
        cars,
        interaction.user
    )

    await interaction.followup.send(
        embed=embed,
        view=view
    )


# ============================================================
# /ADDMONEY
# ============================================================

@bot.tree.command(
    name="addmoney",
    description="Admin & Owner: Add coins to a user"
)
async def addmoney(
    interaction,
    member: discord.Member,
    amount: int
):

    if not can_manage_money(interaction):

        await interaction.response.send_message(
            "❌ You do not have permission to use this command.",
            ephemeral=True
        )
        return

    if amount <= 0:

        await interaction.response.send_message(
            "❌ Enter an amount greater than 0.",
            ephemeral=True
        )
        return

    await interaction.response.defer()

    if is_owner(member.id):

        await interaction.followup.send(
            f"✅ {member.mention} already has unlimited coins (∞)."
        )
        return

    await asyncio.to_thread(
        update_balance,
        member.id,
        amount,
        0
    )

    await interaction.followup.send(
        f"✅ Added {amount:,} coins to {member.mention}'s wallet."
    )


# ============================================================
# /RPG
# ============================================================

@bot.tree.command(
    name="rpg",
    description="Explore the world and earn a random RPG reward"
)
async def rpg(interaction):

    user_id = interaction.user.id
    now = time.time()
    cooldown = 300

    last_used = RPG_COOLDOWNS.get(user_id, 0)

    if not is_owner(user_id) and now - last_used < cooldown:

        remaining = int(cooldown - (now - last_used))

        await interaction.response.send_message(
            f"⏳ Your next adventure is not ready yet. "
            f"Try again in {remaining}s.",
            ephemeral=True
        )
        return

    RPG_COOLDOWNS[user_id] = now

    adventures = [
        (
            "🌲 Forest Trail",
            "You explored a quiet forest trail and found a small pouch.",
            40,
            90
        ),
        (
            "🏛️ Ancient Ruins",
            "You explored some old ruins and discovered a hidden reward.",
            70,
            140
        ),
        (
            "🏝️ Sunny Island",
            "You visited a sunny island and collected a useful treasure.",
            50,
            120
        ),
        (
            "⛰️ Mountain Path",
            "You completed a mountain hike and found a reward at the summit.",
            60,
            130
        )
    ]

    place, story, minimum, maximum = random.choice(adventures)

    reward = random.randint(minimum, maximum)

    await interaction.response.defer()

    await asyncio.to_thread(
        update_balance,
        user_id,
        reward,
        0
    )

    embed = discord.Embed(
        title=f"🧭 RPG Adventure: {place}",
        description=(
            f"{story}\n\n"
            f"💰 You earned **{reward:,} coins**!"
        ),
        color=0x2ECC71
    )

    embed.set_footer(
        text="Adventure cooldown: 5 minutes"
    )

    await interaction.followup.send(embed=embed)


# ============================================================
# START FLASK AND DISCORD
# ============================================================

def run_flask():

    port = int(
        os.environ.get("PORT", "10000")
    )

    app.run(
        host="0.0.0.0",
        port=port,
        use_reloader=False,
        threaded=True
    )


if __name__ == "__main__":

    flask_thread = threading.Thread(
        target=run_flask,
        daemon=True
    )

    flask_thread.start()

    bot.run(DISCORD_TOKEN)
