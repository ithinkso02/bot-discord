import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import discord
from discord.ext import commands
from discord import app_commands
import os
import json
import random

# Tải biến môi trường từ file .env (khi chạy local)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Cấu hình Intent
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# Đọc từ điển từ words.txt
WORDS_FILE = os.path.join(os.path.dirname(__file__), "words.txt")
DATA_FILE = os.path.join(os.path.dirname(__file__), "economy.json")

dictionary = set()
# Map tiếng cuối -> danh sách các từ tiếp theo trong từ điển
next_words_map = {}

def load_dictionary():
    global dictionary, next_words_map
    if os.path.exists(WORDS_FILE):
        with open(WORDS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                word = line.strip().lower()
                parts = word.split()
                if len(parts) == 2:
                    dictionary.add(word)
                    first_part = parts[0]
                    if first_part not in next_words_map:
                        next_words_map[first_part] = []
                    next_words_map[first_part].append(word)
        print(f"Đã tải {len(dictionary)} từ vào từ điển.")
    else:
        print("Không tìm thấy file words.txt!")

# Quản lý số dư & thống kê người chơi (Lưu file JSON)
# Format: { "user_id": { "balance": int, "wins": int, "words": int } }
user_stats = {}

def load_economy():
    global user_stats
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                user_stats = json.load(f)
        except Exception:
            user_stats = {}

def save_economy():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(user_stats, f, ensure_ascii=False, indent=4)

def get_user_data(user_id: int):
    uid = str(user_id)
    if uid not in user_stats:
        user_stats[uid] = {"balance": 0, "wins": 0, "words": 0}
    return user_stats[uid]

def add_word_count(user_id: int):
    data = get_user_data(user_id)
    data["words"] += 1
    save_economy()

def add_win_record(user_id: int, reward: int):
    data = get_user_data(user_id)
    data["wins"] += 1
    data["balance"] += reward
    save_economy()

# Trạng thái game theo channel_id
# Format: { channel_id: { "current_word": str, "used_words": set(), "last_user_id": int, "active": bool } }
games = {}

# Lưu channel được chỉ định chơi game theo guild_id
# Format: { guild_id: channel_id }
allowed_channels = {}

@bot.event
async def on_ready():
    load_dictionary()
    load_economy()
    try:
        # Xóa các lệnh cấp Guild để tránh bị trùng lặp hiển thị 2 lần với lệnh Global
        for guild in bot.guilds:
            bot.tree.clear_commands(guild=guild)
            await bot.tree.sync(guild=guild)
            
        synced = await bot.tree.sync()
        print(f"Đã dọn dẹp lệnh trùng và đồng bộ chuẩn {len(synced)} lệnh Slash Commands toàn cầu!")
    except Exception as e:
        print(f"Lỗi đồng bộ Slash Commands: {e}")
    print(f"Bot đã sẵn sàng với tên: {bot.user}")

def get_valid_start_word():
    # Chọn từ ngẫu nhiên mà từ đó tiếng thứ 2 chắc chắn có từ khác nối tiếp
    valid_candidates = [w for w in dictionary if w.split()[1] in next_words_map and len(next_words_map[w.split()[1]]) > 0]
    if valid_candidates:
        return random.choice(valid_candidates)
    return random.choice(list(dictionary))

@bot.tree.command(name="set_channel", description="Cài đặt kênh chơi game nối từ (Dành cho Admin)")
@app_commands.checks.has_permissions(administrator=True)
async def set_channel(interaction: discord.Interaction, channel: discord.TextChannel = None):
    target_channel = channel or interaction.channel
    guild_id = interaction.guild.id
    
    allowed_channels[guild_id] = target_channel.id
    
    # Tạo game mới cho kênh này
    start_word = get_valid_start_word()
    games[target_channel.id] = {
        "current_word": start_word,
        "used_words": {start_word},
        "last_user_id": None,
        "active": True
    }
    
    first_part, last_part = start_word.split()
    await interaction.response.send_message(f"📌 Đã thiết lập kênh chơi Nối Từ thành: {target_channel.mention}\n🎮 **Trò chơi bắt đầu!** Từ đầu tiên: **{start_word}**\nHãy nối tiếp bằng chữ **{last_part}**!")

@set_channel.error
async def set_channel_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ Bạn cần có quyền **Admin** để dùng lệnh này!", ephemeral=True)

@bot.tree.command(name="start", description="Bắt đầu trò chơi nối từ trong kênh")
async def start_game(interaction: discord.Interaction):
    channel_id = interaction.channel.id
    guild_id = interaction.guild.id if interaction.guild else None
    
    if guild_id in allowed_channels and allowed_channels[guild_id] != channel_id:
        allowed_channel = bot.get_channel(allowed_channels[guild_id])
        await interaction.response.send_message(f"⚠️ Trò chơi chỉ được chơi ở kênh {allowed_channel.mention}!", ephemeral=True)
        return

    if channel_id in games and games[channel_id].get("active"):
        await interaction.response.send_message("⚠️ Trò chơi đã bắt đầu rồi!", delete_after=3)
        return

    start_word = get_valid_start_word()
    games[channel_id] = {
        "current_word": start_word,
        "used_words": {start_word},
        "last_user_id": None,
        "active": True
    }
    first_part, last_part = start_word.split()
    await interaction.response.send_message(f"🎮 **Trò chơi Nối Từ Tiếng Việt đã bắt đầu!**\nTừ đầu tiên: **{start_word}**\nNgười tiếp theo phải nối tiếp từ chữ **{last_part}**!")

@bot.tree.command(name="reset", description="Reset trò chơi và mở vòng mới với từ mới (Trừ $300)")
async def reset_game(interaction: discord.Interaction):
    channel_id = interaction.channel.id
    guild_id = interaction.guild.id if interaction.guild else None

    if guild_id in allowed_channels and allowed_channels[guild_id] != channel_id:
        allowed_channel = bot.get_channel(allowed_channels[guild_id])
        await interaction.response.send_message(f"⚠️ Trò chơi chỉ được chơi ở kênh {allowed_channel.mention}!", ephemeral=True)
        return

    user_data = get_user_data(interaction.user.id)
    if user_data["balance"] < 300:
        await interaction.response.send_message(f"❌ Bạn không đủ **$300** để dùng lệnh `/reset`! Số dư hiện tại của bạn là **${user_data['balance']:,}**.", ephemeral=True)
        return

    # Trừ tiền $300
    user_data["balance"] -= 300
    save_economy()

    random_start_word = get_valid_start_word()
    games[channel_id] = {
        "current_word": random_start_word,
        "used_words": {random_start_word},
        "last_user_id": None,
        "active": True
    }
    first_part, last_part = random_start_word.split()
    await interaction.response.send_message(
        f"🔄 **{interaction.user.display_name}** đã dùng `/reset` (-$300)!\n"
        f"🎲 **Vòng mới bắt đầu!** Từ đầu tiên: **{random_start_word}**\n"
        f"Người tiếp theo phải nối tiếp từ chữ **{last_part}**!\n"
        f"*(Số dư còn lại: ${user_data['balance']:,})*"
    )

@bot.tree.command(name="skip", description="Bỏ qua lượt hiện tại, bot sẽ tự động nối từ tiếp theo (Trừ $300)")
async def skip_word(interaction: discord.Interaction):
    channel_id = interaction.channel.id
    game = games.get(channel_id)

    if not game or not game.get("active"):
        await interaction.response.send_message("Kênh này hiện không có trò chơi nào đang diễn ra.", ephemeral=True)
        return

    user_data = get_user_data(interaction.user.id)
    if user_data["balance"] < 300:
        await interaction.response.send_message(f"❌ Bạn không đủ **$300** để dùng lệnh `/skip`! Số dư hiện tại của bạn là **${user_data['balance']:,}**.", ephemeral=True)
        return

    current_word = game.get("current_word")
    if not current_word:
        await interaction.response.send_message("Chưa có từ hiện tại để bỏ qua!", ephemeral=True)
        return

    # Trừ tiền $300
    user_data["balance"] -= 300
    save_economy()

    last_part = current_word.split()[-1]
    possible_next_words = [w for w in next_words_map.get(last_part, []) if w not in game["used_words"]]

    if possible_next_words:
        bot_word = random.choice(possible_next_words)
        game["current_word"] = bot_word
        game["used_words"].add(bot_word)
        game["last_user_id"] = None

        bot_first, bot_last = bot_word.split()
        msg = f"⏩ **{interaction.user.display_name}** đã dùng `/skip` (-$300)!\nBot nối tiếp: **{bot_word}**\nNgười tiếp theo phải nối tiếp từ chữ **{bot_last}**!\n*(Số dư còn lại: ${user_data['balance']:,})*"
        await interaction.response.send_message(msg)
    else:
        random_start_word = get_valid_start_word()
        game["current_word"] = random_start_word
        game["used_words"] = {random_start_word}
        game["last_user_id"] = None

        first_part, last_part_new = random_start_word.split()
        msg = f"⏩ **{interaction.user.display_name}** đã dùng `/skip` (-$300)!\n🎉 Không còn từ nào để nối tiếp cho chữ **{last_part}**!\n🎲 **Vòng mới bắt đầu!** Từ đầu tiên: **{random_start_word}**\nNgười tiếp theo phải nối tiếp từ chữ **{last_part_new}**!\n*(Số dư còn lại: ${user_data['balance']:,})*"
        await interaction.response.send_message(msg)

@bot.tree.command(name="info", description="Xem thống kê thành tích của bạn hoặc người khác")
async def show_info(interaction: discord.Interaction, target: discord.User = None):
    user = target or interaction.user
    data = get_user_data(user.id)
    
    embed = discord.Embed(
        title=f"📊 Thống kê của {user.display_name}",
        color=discord.Color.blue()
    )
    embed.add_field(name="Số từ", value=f"`{data['words']}`", inline=True)
    embed.add_field(name="Thắng", value=f"`{data['wins']}`", inline=True)
    embed.add_field(name="Tiền", value=f"`${data['balance']:,}`", inline=True)
    
    avatar_url = user.avatar.url if user.avatar else user.default_avatar.url
    embed.set_thumbnail(url=avatar_url)
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="donate", description="Chuyển tiền của bạn cho người chơi khác")
async def donate_money(interaction: discord.Interaction, target: discord.User, amount: int):
    if target.id == interaction.user.id:
        await interaction.response.send_message("❌ Bạn không thể tự chuyển tiền cho chính mình!", ephemeral=True)
        return

    if target.bot:
        await interaction.response.send_message("❌ Bạn không thể chuyển tiền cho Bot!", ephemeral=True)
        return

    if amount <= 0:
        await interaction.response.send_message("❌ Số tiền chuyển phải lớn hơn $0!", ephemeral=True)
        return

    sender_data = get_user_data(interaction.user.id)
    if sender_data["balance"] < amount:
        await interaction.response.send_message(f"❌ Bạn không đủ tiền! Số dư hiện tại của bạn là **${sender_data['balance']:,}**.", ephemeral=True)
        return

    # Thực hiện chuyển tiền
    sender_data["balance"] -= amount
    receiver_data = get_user_data(target.id)
    receiver_data["balance"] += amount
    save_economy()

    embed = discord.Embed(
        title="💸 CHUYỂN TIỀN THÀNH CÔNG!",
        description=f"**{interaction.user.mention}** đã chuyển **${amount:,}** cho **{target.mention}**!",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@bot.event
async def on_message(message):
    # Bỏ qua tin nhắn từ bot hoặc không có nội dung
    if message.author.bot:
        return

    # Bỏ qua nếu là lệnh bắt đầu bằng !
    if message.content.startswith("!"):
        return

    channel_id = message.channel.id
    guild_id = message.guild.id if message.guild else None

    # Nếu máy chủ đã thiết lập kênh riêng, chỉ cho phép nhắn trong kênh đó
    if guild_id in allowed_channels and allowed_channels[guild_id] != channel_id:
        return

    game = games.get(channel_id)

    # Kiểm tra xem game có đang active không
    if not game or not game.get("active"):
        return

    word = message.content.strip().lower()
    parts = word.split()

    # Kiểm tra từ ghép 2 tiếng
    if len(parts) != 2:
        return

    # Lượt chơi không được liên tiếp từ 1 người (tuỳ chọn)
    if game["last_user_id"] == message.author.id:
        await message.channel.send(f"⚠️ {message.author.mention}, bạn vừa trả lời rồi! Hãy chờ người khác tiếp từ.", delete_after=3)
        return

    # Kiểm tra từ có trong từ điển không
    if word not in dictionary:
        await message.add_reaction("❌")
        await message.channel.send(f"❌ Từ **'{word}'** không có trong từ điển!", delete_after=3)
        return

    # Kiểm tra từ đã dùng chưa
    if word in game["used_words"]:
        await message.add_reaction("⚠️")
        await message.channel.send(f"⚠️ Từ **'{word}'** đã được sử dụng rồi!", delete_after=3)
        return

    # Nếu đã có từ hiện tại, kiểm tra chữ nối
    if game["current_word"]:
        last_word_parts = game["current_word"].split()
        expected_first = last_word_parts[-1]
        
        if parts[0] != expected_first:
            await message.add_reaction("❌")
            await message.channel.send(f"❌ Từ phải bắt đầu bằng **'{expected_first}'**! (Từ gần nhất: **{game['current_word']}**)", delete_after=3)
            return

    # Cập nhật trạng thái game
    game["current_word"] = word
    game["used_words"].add(word)
    game["last_user_id"] = message.author.id

    # Cộng số từ đã nối thành công cho người chơi
    add_word_count(message.author.id)

    await message.add_reaction("✅")

    # Kiểm tra xem từ vừa nhập (tiếng thứ 2) còn từ nào để nối tiếp không
    next_first_word = parts[1]
    possible_next_words = [w for w in next_words_map.get(next_first_word, []) if w not in game["used_words"]]

    if not possible_next_words:
        # CHIẾN THẮNG! Không còn từ nối tiếp (Thưởng $700)
        reward = 700
        add_win_record(message.author.id, reward)

        embed = discord.Embed(
            title="🏆 CHIẾN THẮNG!",
            description=f"Không còn từ nối cho **{next_first_word}**!\nThưởng: **${reward}** cho {message.author.mention}",
            color=discord.Color.gold()
        )
        await message.channel.send(embed=embed)

        # Tự động chọn 1 từ mới ngẫu nhiên để mở vòng chơi mới
        random_start_word = get_valid_start_word()
        
        # Reset lại danh sách từ đã dùng và set từ mở đầu mới
        game["current_word"] = random_start_word
        game["used_words"] = {random_start_word}
        game["last_user_id"] = None

        first_part, last_part = random_start_word.split()
        await message.channel.send(f"🎲 **Vòng mới bắt đầu!** Từ đầu tiên: **{random_start_word}**")

# Token được đọc từ biến môi trường DISCORD_TOKEN (file .env hoặc Cloud settings)
TOKEN = os.getenv("DISCORD_TOKEN")

if __name__ == "__main__":
    if not TOKEN:
        print("Vui long thiet lap bien moi truong DISCORD_TOKEN trong file .env hoac Cloud settings.")
    else:
        bot.run(TOKEN)
