import discord
from discord.ext import commands
from discord.ui import Button, View, Modal, TextInput, Select
from discord import app_commands
import datetime
import json
import os
import re
import sys
import importlib
from pathlib import Path
import traceback
from typing import Optional

from warehouse_system import (
    load_warehouse_settings, save_warehouse_settings, has_warehouse_access,
    has_warehouse_management, create_warehouse_embed, WarehouseMainView,
    show_cart, send_warehouse_request, clear_user_cart, handle_warehouse_approve,
    handle_warehouse_reject
)

# Константы по умолчанию
BOT_ADMIN_ID = 852860162166489119
MIN_RANK_FOR_HR = "Капитан"
REQUESTS_CHANNEL = 1401272012185276599
LOG_CHANNEL = 1401276964366712912
REQUEST_STATUS_CHANNEL = REQUESTS_CHANNEL

RANK_HIERARCHY = [
    "Рядовой Полиции",
    "Младший сержант Полиции",
    "Сержант Полиции",
    "Старший сержант Полиции",
    "Старшина Полиции",
    "Прапорщик Полиции",
    "Старший Прапорщик Полиции",
    "Младший Лейтенант Полиции",
    "Лейтенант Полиции",
    "Старший Лейтенант Полиции",
    "Капитан Полиции",
    "Майор Полиции",
    "Подполковник Полиции",
    "Полковник Полиции",
    "Генерал-Майор Полиции"
]

POSITIONS = [
    "Без должности",
    "Командир отделения",
    "Зам. командира отделения"
]

DIVISIONS = ["Аккадемия УВД", "ППС", "ОРЛС", "ГРОМ"]

DATA_FILE = "personnel_data.json"
SETTINGS_FILE = "bot_settings.json"

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

class RequestData:
    def __init__(self):
        self.recruitment_requests = {}
        self.dismissal_requests = {}

request_data = RequestData()

# Функции для работы с данными
def load_data():
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"personnel": {}}, f)
        return {"personnel": {}}
    
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
            if not content.strip():
                return {"personnel": {}}
            return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"personnel": {}}, f)
        return {"personnel": {}}

def save_data(data):
    temp_file = DATA_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    
    if os.path.exists(DATA_FILE):
        os.replace(temp_file, DATA_FILE)
    else:
        os.rename(temp_file, DATA_FILE)

def load_settings():
    if not os.path.exists(SETTINGS_FILE):
        default_settings = {
            "channels": {
                "requests": REQUESTS_CHANNEL,
                "logs": LOG_CHANNEL,
                "status": REQUEST_STATUS_CHANNEL
            },
            "roles": {
                "recruitment": None,
                "hr_management": None,
                "dismissal": None
            },
            "admins": [BOT_ADMIN_ID],
            "moderators": []
        }
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(default_settings, f, ensure_ascii=False, indent=4)
        return default_settings
    
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            content = f.read()
            if not content.strip():
                return load_settings()  # Пересоздаем настройки если файл пустой
            return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError):
        return load_settings()  # Пересоздаем настройки при ошибке

def save_settings(settings):
    temp_file = SETTINGS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=4)
    
    if os.path.exists(SETTINGS_FILE):
        os.replace(temp_file, SETTINGS_FILE)
    else:
        os.rename(temp_file, SETTINGS_FILE)

# Функции проверки прав
def is_bot_admin(member: discord.Member):
    settings = load_settings()
    return member.id == BOT_ADMIN_ID or member.id in settings.get("admins", [])

def is_bot_moderator(member: discord.Member):
    settings = load_settings()
    return member.id in settings.get("moderators", []) or is_bot_admin(member)

def has_recruitment_permissions(member: discord.Member):
    settings = load_settings()
    recruitment_role_id = settings["roles"].get("recruitment")
    
    if is_bot_admin(member) or is_bot_moderator(member):
        return True
    
    if recruitment_role_id:
        return any(role.id == recruitment_role_id for role in member.roles)
    
    # Fallback to old system
    return has_hr_permissions(member)

def has_hr_permissions(member: discord.Member):
    settings = load_settings()
    hr_role_id = settings["roles"].get("hr_management")
    
    if is_bot_admin(member) or is_bot_moderator(member):
        return True
    
    if hr_role_id:
        return any(role.id == hr_role_id for role in member.roles)
    
    # Fallback to old system
    if member.id == BOT_ADMIN_ID:
        return True
    
    for role in member.roles:
        if role.name in RANK_HIERARCHY:
            rank_index = RANK_HIERARCHY.index(role.name)
            min_rank_index = RANK_HIERARCHY.index(MIN_RANK_FOR_HR)
            return rank_index >= min_rank_index
    return False

def has_dismissal_permissions(member: discord.Member):
    settings = load_settings()
    dismissal_role_id = settings["roles"].get("dismissal")
    
    if is_bot_admin(member) or is_bot_moderator(member):
        return True
    
    if dismissal_role_id:
        return any(role.id == dismissal_role_id for role in member.roles)
    
    # Fallback to old system
    return has_hr_permissions(member)

# Класс HR системы
class HRSystem:
    @staticmethod
    async def log_action(
        action: str,
        target: discord.Member,
        executor: discord.Member,
        reason: str = None,
        old_rank: str = None,
        new_rank: str = None,
        position: str = None,
        division: str = None
    ):
        settings = load_settings()
        log_channel_id = settings["channels"].get("logs", LOG_CHANNEL)
        log_channel = bot.get_channel(log_channel_id)
        
        if log_channel is None:
            print("Ошибка: канал логов не найден!")
            return
        
        reason = reason or "Не указана"
        old_rank = old_rank or "Не указано"
        new_rank = new_rank or "Не указано"
        position = position or "Не указана"
        division = division or "Не указано"
        
        executor_data = HRSystem.get_personnel(executor) or {}
        executor_name = executor_data.get("name", executor.display_name)
        executor_static = executor_data.get("static", "Не указан")
        
        target_data = HRSystem.get_personnel(target) or {}
        target_division = target_data.get("division", "Не указано")
        target_rank = target_data.get("rank", "Не указано")
        
        embed = discord.Embed(
            title=f"📝 Кадровый аудит Управления Внутренних Дел",
            color=0x2E73F0,
            timestamp=datetime.datetime.now()
        )
        
        embed.set_thumbnail(url="https://cdn.discordapp.com/attachments/1401272012185276599/1412833532266418236/uvd.png?ex=68b9bb43&is=68b869c3&hm=aac09a72f63e8158a848deeee3dc279d6db20ead145b21b952e892567bc01fcb&")
        
        embed.add_field(
            name="Кадровую отписал", 
            value=f"{executor_name} | {executor_static}",
            inline=False
        )
        embed.add_field(
            name="Имя Фамилия | 6 цифр статика", 
            value=f"{target_data.get('name', target.display_name)} | {target_data.get('static', 'Не указан')}", 
            inline=False
        )

        embed.add_field(name="Дата Действия", value=datetime.datetime.now().strftime("%d-%m-%Y"), inline=False)
        embed.add_field(name="Действие", value=action, inline=False)
        text_before_embed = f"{target.mention}"
        embed.add_field(name="Звание", value=f"{target_rank}", inline=False)
        embed.add_field(name="Подразделение", value=f"{target_division}", inline=False)

        if reason:
            embed.add_field(name="Причина", value=reason, inline=False)
        
        try:
            await log_channel.send(content=text_before_embed, embed=embed)
        except Exception as e:
            print(f"Ошибка при отправке лога: {e}")

    @staticmethod
    def add_personnel(member: discord.Member, recruiter: discord.Member, division: str = "Аккадемия УВД"):
        data = load_data()
        
        name_parts = member.display_name.split()
        name = name_parts[0] if len(name_parts) > 0 else member.name
        surname = name_parts[1] if len(name_parts) > 1 else ""
        full_name = f"{name} {surname}".strip()
        
        data["personnel"][str(member.id)] = {
            "name": full_name,
            "division": division,
            "rank": "Рядовой Полиции",
            "position": "",
            "recruiter": recruiter.display_name,
            "join_date": datetime.datetime.now().strftime("%d.%m.%Y %H:%M"),
            "static": ""
        }
        
        return save_data(data)

    @staticmethod
    def remove_personnel(member: discord.Member):
        data = load_data()
        if str(member.id) in data["personnel"]:
            del data["personnel"][str(member.id)]
            return save_data(data)
        return False

    @staticmethod
    def update_personnel(member: discord.Member, **kwargs):
        data = load_data()
        if str(member.id) in data["personnel"]:
            data["personnel"][str(member.id)].update(kwargs)
            return save_data(data)
        return False

    @staticmethod
    def get_personnel(member: discord.Member):
        data = load_data()
        return data["personnel"].get(str(member.id))

    @staticmethod
    def get_all_personnel(division: str = None):
        data = load_data()
        if division:
            return {k: v for k, v in data["personnel"].items() if v["division"] == division}
        return data["personnel"]

# Модальные окна
class EditPersonnelModal(Modal, title='Редактирование сотрудника'):
    def __init__(self, member: discord.Member):
        super().__init__()
        self.member = member
        data = HRSystem.get_personnel(member) or {}
        
        self.name = TextInput(
            label='Имя',
            default=data.get("name", "").split()[0] if data.get("name") else "",
            required=True
        )
        self.surname = TextInput(
            label='Фамилия',
            default=data.get("name", "").split()[1] if data.get("name") and len(data.get("name", "").split()) > 1 else "",
            required=True
        )
        self.static = TextInput(
            label='Статик',
            default=data.get("static", ""),
            required=False
        )
        self.position = TextInput(
            label='Должность',
            default=data.get("position", ""),
            required=False
        )
        
        self.add_item(self.name)
        self.add_item(self.surname)
        self.add_item(self.static)
        self.add_item(self.position)
    
    async def on_submit(self, interaction: discord.Interaction):
        updates = {
            "name": f"{self.name.value} {self.surname.value}",
            "static": self.static.value,
            "position": self.position.value
        }
        
        if HRSystem.update_personnel(self.member, **updates):
            await interaction.response.send_message(
                f"✅ Данные {self.member.mention} успешно обновлены!",
                ephemeral=True
            )
            
            await HRSystem.log_action(
                action="Редактирование данных",
                target=self.member,
                executor=interaction.user,
                **updates
            )
        else:
            await interaction.response.send_message(
                "❌ Не удалось обновить данные сотрудника!",
                ephemeral=True
            )

class RecruitmentForm(Modal, title='Заявка на вступление'):
    name = TextInput(label='Имя', placeholder='Иван', required=True)
    surname = TextInput(label='Фамилия', placeholder='Иванов', required=True)
    age = TextInput(label='Статик(6цифр XXX-XXX)', placeholder='XXX-XXX', required=True)
    experience = TextInput(
        label='Порядок набора',
        placeholder='Собеседование',
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        settings = load_settings()
        requests_channel_id = settings["channels"].get("requests", REQUESTS_CHANNEL)
        channel = bot.get_channel(requests_channel_id)

        embed = discord.Embed(
            title="📋 Заявка на получение роли",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="👤 Заявитель", value=f"<@{interaction.user.id}>", inline=False)
        embed.add_field(name="📝 Имя Фамилия", value=self.name.value + " " + self.surname.value, inline=True)
        embed.add_field(name="🔢 Статик", value=self.age.value, inline=True)
        embed.add_field(name="🎖️ Звание", value="Рядовой Полиции", inline=True)
        embed.add_field(name="📋 Порядок набора", value=self.experience.value, inline=False)

        if channel:
            view = RecruitmentRequestView()
            await channel.send(embed=embed, view=view)
            await interaction.response.send_message(
                "✅ Ваша заявка успешно отправлена на рассмотрение!",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "❌ Ошибка: канал для заявок не найден!",
                ephemeral=True
            )

class DismissalForm(Modal, title='Рапорт на увольнение'):
    reason = TextInput(
        label='Причина увольнения',
        style=discord.TextStyle.paragraph,
        placeholder='Опишите причину вашего увольнения',
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        settings = load_settings()
        requests_channel_id = settings["channels"].get("requests", REQUESTS_CHANNEL)
        channel = bot.get_channel(requests_channel_id)
        
        embed = discord.Embed(
            title="🚨 Рапорт на увольнение",
            description=f"## <@{interaction.user.id}> подал рапорт на увольнение!",
            color=discord.Color.red(),
            timestamp=datetime.datetime.now()
        )
        text_before_embed = f"<@{interaction.user.id}>"
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        with open('personnel_data.json', 'r', encoding='utf-8') as file:
            data = json.load(file)

        user_id = str(interaction.user.id)
        full_name = data["personnel"][user_id]["name"]
        staticc = data["personnel"][user_id]["static"]
        divisionn = data["personnel"][user_id]["division"]
        rankk = data["personnel"][user_id]["rank"]

        embed.add_field(name="Имя Фамилия", value=full_name, inline=True)
        embed.add_field(name="Статик", value=staticc, inline=True)
        embed.add_field(name="Подразделение", value=divisionn, inline=True)
        embed.add_field(name="Звание", value=rankk, inline=True)
        embed.add_field(name="Причина увольнения", value=self.reason.value, inline=False)
        embed.set_footer(text=f"Отправлено: {interaction.user.display_name}")

        if channel:
            view = DismissalRequestView(interaction.user.id)
            await channel.send(content=text_before_embed, embed=embed, view=view)
            await interaction.response.send_message(
                "✅ Ваш рапорт на увольнение успешно отправлен!",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "❌ Ошибка: канал для заявок не найден!",
                ephemeral=True
            )

# View классы
class RecruitmentRequestView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        approve_button = Button(label="Одобрить", style=discord.ButtonStyle.green, emoji="✅", custom_id="recruitment_approve")
        reject_button = Button(label="Отклонить", style=discord.ButtonStyle.red, emoji="❌", custom_id="recruitment_reject")
        
        self.add_item(approve_button)
        self.add_item(reject_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return has_recruitment_permissions(interaction.user)

class DismissalRequestView(View):
    def __init__(self, author_id: int):
        super().__init__(timeout=None)
        self.author_id = author_id
        
        approve_button = Button(label="Одобрить", style=discord.ButtonStyle.green, emoji="✅", custom_id="dismissal_approve")
        reject_button = Button(label="Отклонить", style=discord.ButtonStyle.red, emoji="❌", custom_id="dismissal_reject")
        
        self.add_item(approve_button)
        self.add_item(reject_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return has_dismissal_permissions(interaction.user) or interaction.user.id == self.author_id

class ConfirmDeleteView(View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        
        confirm_button = Button(label="Да, удалить", style=discord.ButtonStyle.red, emoji="⚠️", custom_id="confirm_delete")
        cancel_button = Button(label="Отмена", style=discord.ButtonStyle.gray, custom_id="cancel_delete")
        
        self.add_item(confirm_button)
        self.add_item(cancel_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id or has_dismissal_permissions(interaction.user)

# Настройки View
class SettingsView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        channel_button = Button(label="Настройка каналов", style=discord.ButtonStyle.primary, emoji="📝", custom_id="settings_channels")
        roles_button = Button(label="Настройка ролей", style=discord.ButtonStyle.primary, emoji="👑", custom_id="settings_roles")
        admins_button = Button(label="Управление админами", style=discord.ButtonStyle.success, emoji="⚙️", custom_id="settings_admins")
        moderators_button = Button(label="Управление модераторами", style=discord.ButtonStyle.success, emoji="🛠️", custom_id="settings_moderators")
        reload_button = Button(label="Перезагрузить бота", style=discord.ButtonStyle.danger, emoji="🔄", custom_id="settings_reload")
        
        self.add_item(channel_button)
        self.add_item(roles_button)
        self.add_item(admins_button)
        self.add_item(moderators_button)
        self.add_item(reload_button)

class ChannelSettingsView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        requests_button = Button(label="Канал заявок", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="channel_requests")
        logs_button = Button(label="Канал логов", style=discord.ButtonStyle.secondary, emoji="📊", custom_id="channel_logs")
        status_button = Button(label="Канал статусов", style=discord.ButtonStyle.secondary, emoji="🔄", custom_id="channel_status")
        back_button = Button(label="Назад", style=discord.ButtonStyle.gray, emoji="◀️", custom_id="settings_back")
        
        self.add_item(requests_button)
        self.add_item(logs_button)
        self.add_item(status_button)
        self.add_item(back_button)

class RoleSettingsView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        recruitment_button = Button(label="Роль заявок", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="role_recruitment")
        hr_button = Button(label="Роль кадров", style=discord.ButtonStyle.secondary, emoji="👔", custom_id="role_hr")
        dismissal_button = Button(label="Роль увольнений", style=discord.ButtonStyle.secondary, emoji="🚪", custom_id="role_dismissal")
        back_button = Button(label="Назад", style=discord.ButtonStyle.gray, emoji="◀️", custom_id="settings_back")
        
        self.add_item(recruitment_button)
        self.add_item(hr_button)
        self.add_item(dismissal_button)
        self.add_item(back_button)

class AdminManagementView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        add_admin_button = Button(label="Добавить админа", style=discord.ButtonStyle.success, emoji="➕", custom_id="admin_add")
        remove_admin_button = Button(label="Удалить админа", style=discord.ButtonStyle.danger, emoji="➖", custom_id="admin_remove")
        list_admins_button = Button(label="Список админов", style=discord.ButtonStyle.primary, emoji="📋", custom_id="admin_list")
        back_button = Button(label="Назад", style=discord.ButtonStyle.gray, emoji="◀️", custom_id="settings_back")
        
        self.add_item(add_admin_button)
        self.add_item(remove_admin_button)
        self.add_item(list_admins_button)
        self.add_item(back_button)

class ModeratorManagementView(View):
    def __init__(self):
        super().__init__(timeout=None)
        
        add_mod_button = Button(label="Добавить модератора", style=discord.ButtonStyle.success, emoji="➕", custom_id="mod_add")
        remove_mod_button = Button(label="Удалить модератора", style=discord.ButtonStyle.danger, emoji="➖", custom_id="mod_remove")
        list_mods_button = Button(label="Список модераторов", style=discord.ButtonStyle.primary, emoji="📋", custom_id="mod_list")
        back_button = Button(label="Назад", style=discord.ButtonStyle.gray, emoji="◀️", custom_id="settings_back")
        
        self.add_item(add_mod_button)
        self.add_item(remove_mod_button)
        self.add_item(list_mods_button)
        self.add_item(back_button)

# Обработчики взаимодействий
async def handle_recruitment_approve(interaction: discord.Interaction):
    try:
        if not has_recruitment_permissions(interaction.user):
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ У вас нет прав для одобрения заявок!", ephemeral=True)
            return

        embed = interaction.message.embeds[0]
        user_id = int(embed.fields[0].value[2:-1])
        member = interaction.guild.get_member(user_id)
        
        if not member:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Пользователь не найден на сервере!", ephemeral=True)
            return

        full_name = None
        static = None
        reason = None
        
        for field in embed.fields:
            if field.name == "📝 Имя Фамилия":
                full_name = field.value
            elif field.name == "🔢 Статик":
                static = field.value
            elif field.name == "📋 Порядок набора":
                reason = field.value
        
        if not full_name:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Не найдено поле с именем в заявке!", ephemeral=True)
            return

        try:
            await member.edit(nick=f"Курсант | {full_name}")
        except discord.Forbidden:
            pass

        HRSystem.add_personnel(member, interaction.user)
        updates = {
            "name": full_name,
            "static": static if static else "",
            "division": "Аккадемия УВД"
        }
        HRSystem.update_personnel(member, **updates)

        try:
            roles_to_add = [
                discord.utils.get(interaction.guild.roles, name="Управление внутренних дел"),
                discord.utils.get(interaction.guild.roles, name="Рядовой Полиции"),
                discord.utils.get(interaction.guild.roles, name="Академия УВД")
            ]
            
            for role in roles_to_add:
                if role:
                    await member.add_roles(role)
        except Exception as e:
            print(f"Ошибка при выдаче ролей: {e}")

        new_embed = embed.copy()
        new_embed.color = discord.Color.green()
        new_embed.add_field(
            name="✅ Статус",
            value=f"Одобрено инструктором ОРЛС {interaction.user.mention}",
            inline=False
        )

        await interaction.message.edit(embed=new_embed, view=None)

        await HRSystem.log_action(
            action="Принятие на службу",
            target=member,
            executor=interaction.user,
            division="Аккадемия УВД",
            reason=reason or "Не указана",
            new_rank="Рядовой Полиции"
        )

        try:
            await member.send("🎉 Ваша заявка на вступление была одобрена! Добро пожаловать в ряды УВД по ЦАО!")
        except discord.Forbidden:
            pass

        if not interaction.response.is_done():
            await interaction.response.send_message("✅ Заявка успешно одобрена!", ephemeral=True)

    except Exception as e:
        print(f"Ошибка в handle_recruitment_approve: {e}")
        if not interaction.response.is_done():
            await interaction.response.send_message(
                "❌ Произошла ошибка при обработке заявки!",
                ephemeral=True
            )

async def handle_recruitment_reject(interaction: discord.Interaction):
    if not has_recruitment_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для отклонения заявок!", ephemeral=True)
        return
    
    embed = interaction.message.embeds[0]
    user_id = int(embed.fields[0].value[2:-1])
    member = interaction.guild.get_member(user_id)
    
    embed.color = discord.Color.red()
    embed.add_field(name="Статус", value=f"❌ Отклонена инструктором ОРЛС {interaction.user.mention}", inline=True)
    
    await interaction.message.edit(embed=embed, view=None)
    
    settings = load_settings()
    status_channel_id = settings["channels"].get("status", REQUEST_STATUS_CHANNEL)
    status_channel = bot.get_channel(status_channel_id)
    
    if status_channel:
        await status_channel.send(embed=embed)
    
    if member:
        try:
            await member.send("😔 Ваша заявка на вступление была отклонена. Вы можете подать новую заявку позже.")
        except discord.Forbidden:
            pass
    
    await interaction.response.send_message("✅ Заявка успешно отклонена!", ephemeral=True)

async def handle_dismissal_approve(interaction: discord.Interaction):
    if not has_dismissal_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для одобрения рапортов!", ephemeral=True)
        return
    
    embed = interaction.message.embeds[0]
    user_id = int(embed.description.split()[1][2:-1])
    member = interaction.guild.get_member(user_id)
    
    if not member:
        await interaction.response.send_message("❌ Пользователь не найден на сервере!", ephemeral=True)
        return
    
    data = HRSystem.get_personnel(member)
    
    reason = None
    for field in embed.fields:
        if field.name == "Причина увольнения":
            reason = field.value
            break
    
    if data:
        full_name = data["name"]
        division = data.get("division", "Не указано")
        rank = data.get("rank", "Не указано")
        static = data.get("static", "Не указан")
        
        roles_to_remove = [role for role in member.roles if role.name != "@everyone"]
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove)
        
        try:
            await member.edit(nick=f"Уволен | {full_name}")
        except discord.Forbidden:
            pass
        
        await HRSystem.log_action(
            action="Увольнение",
            target=member,
            executor=interaction.user,
            division=division,
            reason=reason or "Не указана"
        )
    else:
        try:
            await member.edit(nick=f"Уволен | {member.display_name}")
        except discord.Forbidden:
            pass
        
        await HRSystem.log_action(
            action="Увольнение (не был в базе)",
            target=member,
            executor=interaction.user,
            division="Не указано",
            reason=reason or "Не указана"
        )
    
        HRSystem.remove_personnel(member)

    new_embed = embed.copy()
    new_embed.color = discord.Color.green()
    new_embed.add_field(
        name="✅ Обработано", 
        value=f"Сотрудник: {interaction.user.mention}\nВремя: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}", 
        inline=True
    )
    
    await interaction.message.edit(embed=new_embed, view=None)
    
    try:
        await member.send("ℹ️ Ваш рапорт на увольнение был одобрен. Спасибо за службу!")
    except discord.Forbidden:
        pass
    
    await interaction.response.send_message("✅ Рапорт на увольнение успешно одобрен!", ephemeral=True)

async def handle_dismissal_reject(interaction: discord.Interaction):
    if not has_dismissal_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для отклонения рапортов!", ephemeral=True)
        return
    
    embed = interaction.message.embeds[0]
    user_id = int(embed.description.split()[1][2:-1])
    member = interaction.guild.get_member(user_id)
    
    embed.color = discord.Color.red()
    embed.add_field(name="❌Обработано", value=f"Сотрудник: {interaction.user.mention}\nВремя: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}", inline=True)
    
    await interaction.message.edit(embed=embed, view=None)
    
    if member:
        try:
            await member.send("ℹ️ Ваш рапорт на увольнение был отклонен. Обратитесь к командованию для уточнения деталей.")
        except discord.Forbidden:
            pass
    
    await interaction.response.send_message("✅ Рапорт на увольнение успешно отклонен!", ephemeral=True)

async def handle_dismissal_delete(interaction: discord.Interaction):
    try:
        embed = interaction.message.embeds[0]
        description = embed.description
        match = re.search(r'<@(\d+)>', description)
        
        if not match:
            await interaction.response.send_message(
                "❌ Не удалось определить автора рапорта!",
                ephemeral=True
            )
            return
            
        author_id = int(match.group(1))
        
        if interaction.user.id != author_id and not has_dismissal_permissions(interaction.user):
            await interaction.response.send_message(
                "❌ Вы можете удалять только свои рапорты!",
                ephemeral=True
            )
            return
        
        confirm_embed = discord.Embed(
            title="⚠️ Подтвердите удаление",
            description=f"Вы действительно хотите удалить этот рапорт?",
            color=discord.Color.orange()
        )
        
        view = ConfirmDeleteView(author_id)
        await interaction.response.send_message(embed=confirm_embed, view=view, ephemeral=True)
    except Exception as e:
        print(f"Ошибка при обработке удаления: {e}")
        await interaction.response.send_message(
            "❌ Произошла ошибка при обработке запроса!",
            ephemeral=True
        )

async def handle_confirm_delete(interaction: discord.Interaction, user_id: int):
    try:
        original_message = None
        async for message in interaction.channel.history(limit=100):
            if message.embeds and message.embeds[0].description:
                description = message.embeds[0].description
                user_mention = re.search(r'<@(\d+)>', description)
                if user_mention and int(user_mention.group(1)) == user_id:
                    original_message = message
                    break
        
        if original_message:
            await original_message.delete()
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    f"✅ Рапорт на увольнение пользователя <@{user_id}> был удален.",
                    ephemeral=True
                )
        else:
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    "❌ Не удалось найти исходный рапорт для удаления!",
                    ephemeral=True
                )
        
        try:
            await interaction.message.delete()
        except discord.NotFound:
            pass

    except Exception as e:
        print(f"Ошибка при удалении рапорта: {e}")
        # УБРАТЬ asyncio.run() отсюда если есть!
        if not interaction.response.is_done():
            await interaction.response.send_message(
                "❌ Произошла ошибка при удалении рапорта!",
                ephemeral=True
            )

# Команды бота
@bot.tree.command(name="настройки", description="Панель управления настройками бота")
async def settings_command(interaction: discord.Interaction):
    if not is_bot_admin(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    embed = discord.Embed(
        title="⚙️ Панель управления ботом",
        description="Выберите раздел для настройки:",
        color=discord.Color.blue()
    )
    
    embed.add_field(
        name="📝 Настройка каналов",
        value="Настройка каналов для заявок, логов и статусов",
        inline=False
    )
    
    embed.add_field(
        name="👑 Настройка ролей",
        value="Настройка ролей для доступа к различным функциям",
        inline=False
    )
    
    embed.add_field(
        name="⚙️ Управление админами",
        value="Добавление и удаление администраторов бота",
        inline=False
    )
    
    embed.add_field(
        name="🛠️ Управление модераторами",
        value="Добавление и удаление модераторов бота",
        inline=False
    )
    
    embed.add_field(
        name="🔄 Перезагрузка",
        value="Горячая перезагрузка бота",
        inline=False
    )
    
    view = SettingsView()
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

@bot.tree.command(name="вызвать_действие", description="Вызвать определенное действие (только для админов)")
@app_commands.describe(действие="Выберите действие для вызова")
@app_commands.choices(действие=[
    app_commands.Choice(name="Получение роли", value="role"),
    app_commands.Choice(name="Рапорт на увольнение", value="dismissal"),
    app_commands.Choice(name="Запрос склада", value="warehouse")
])
async def call_action(interaction: discord.Interaction, действие: app_commands.Choice[str]):
    if not is_bot_admin(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    if действие.value == "role":
        recruitment_embed = discord.Embed(
            title="🎖️ Получение ролей на сервере",
            description="Добро пожаловать! Для получения соответствующих ролей на сервере выберите подходящий вариант ниже.\n"
            "### 📋 Важная информация:\n"
            "> • Одна заявка - подавайте только одну заявку за раз\n"
            "> • Достоверные данные - указывайте только правдивую информацию\n"
            "> • Доказательства - приложите ссылки на подтверждающие документы (если требуется)\n"
            "> • Терпение - дождитесь рассмотрения (у нас есть 24 часа)\n"
            " \n"
            "## ⏰ Время рассмотрения: обычно до 24 часов\n",
            color=0x69ED69  # Зеленый цвет
        )
        recruitment_embed.add_field(
            name="Собеседование",
            value="> • Участвуете в собеседовании\n",
            inline=True
        )
        recruitment_embed.set_footer(text="Нажмите на соответствующую кнопку ниже для подачи заявки")
        
        # Создаем кнопку и добавляем ее в View правильно
        recruitment_button = Button(label="Подать заявку на вступление", style=discord.ButtonStyle.green, emoji="🎖️")
        
        async def recruitment_callback(interaction: discord.Interaction):
            await interaction.response.send_modal(RecruitmentForm())
        
        recruitment_button.callback = recruitment_callback
        
        # Создаем View и добавляем кнопку
        recruitment_view = View()
        recruitment_view.add_item(recruitment_button)
        
        await interaction.response.send_message(embed=recruitment_embed, view=recruitment_view)
    
    elif действие.value == "warehouse":
        embed = await create_warehouse_embed()
        view = WarehouseMainView()
        await interaction.response.send_message(embed=embed, view=view)

    elif действие.value == "dismissal":
        dismissal_embed = discord.Embed(
            title="Рапорты на увольнение",
            description="Нажмите на кнопку ниже, чтобы отправить рапорт на увольнение.",
            color=0x0000ff  # Синий цвет
        )
        dismissal_embed.add_field(
            name="Инструкция",
            value="1. Нажмите на кнопку и заполните открывшуюся форму\n2. Нажмите 'Отправить'\n3. Ваш рапорт будет рассматриваться в течении __24 часов__.",
            inline=False
        )
        
        # Создаем кнопку и добавляем ее в View правильно
        dismissal_button = Button(label="Подать рапорт на увольнение", style=discord.ButtonStyle.red, emoji="🚪")
        
        async def dismissal_callback(interaction: discord.Interaction):
            await interaction.response.send_modal(DismissalForm())
        
        dismissal_button.callback = dismissal_callback
        
        # Создаем View и добавляем кнопку
        dismissal_view = View()
        dismissal_view.add_item(dismissal_button)
        
        await interaction.response.send_message(embed=dismissal_embed, view=dismissal_view)

@bot.tree.command(name="чc", description="Добавить пользователя в черный список")
@app_commands.describe(
    имя_фамилия="Имя и фамилия нарушителя",
    статик="Статик нарушителя (формат XXX-XXX)",
    причина="Причина добавления в черный список",
    дата_начала="Дата начала (ДД.ММ.ГГГГ)",
    дата_окончания="Дата окончания (ДД.ММ.ГГГГ)",
    доказательства="Ссылка на сообщение с доказательствами"
)
async def blacklist(
    interaction: discord.Interaction,
    имя_фамилия: str,
    статик: str,
    причина: str,
    дата_начала: str,
    дата_окончания: str,
    доказательства: str
):
    if not has_hr_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    if not re.match(r'^\d{3}-\d{3}$', статик):
        await interaction.response.send_message(
            "❌ Неверный формат статика! Используйте формат XXX-XXX",
            ephemeral=True
        )
        return
    
    date_pattern = r'^\d{2}\.\d{2}\.\d{4}$'
    if not re.match(date_pattern, дата_начала) or not re.match(date_pattern, дата_окончания):
        await interaction.response.send_message(
            "❌ Неверный формат даты! Используйте формат ДД.ММ.ГГГГ",
            ephemeral=True
        )
        return
    
    executor_data = HRSystem.get_personnel(interaction.user) or {}
    executor_name = executor_data.get("name", interaction.user.display_name)
    executor_static = executor_data.get("static", "Не указан")
    
    embed = discord.Embed(
        title="📋 Новое дело",
        color=discord.Color.dark_red(),
    )
    
    embed.set_thumbnail(url="https://cdn.discordapp.com/attachments/1401272012185276599/1412833532266418236/uvd.png?ex=68b9bb43&is=68b869c3&hm=aac09a72f63e8158a848deeee3dc279d6db20ead145b21b952e892567bc01fcb&")
    
    embed.add_field(
        name="1. Кто выдаёт",
        value=f"{executor_name} | {executor_static}",
        inline=False
    )
    embed.add_field(
        name="2. Кому",
        value=f"{имя_фамилия} | {статик}",
        inline=False
    )
    embed.add_field(
        name="3. Причина",
        value=причина,
        inline=False
    )
    embed.add_field(
        name="4. Дата начала",
        value=дата_начала,
        inline=True
    )
    embed.add_field(
        name="5. Дата окончания",
        value=дата_окончания,
        inline=True
    )
    embed.add_field(
        name="6. Доказательства",
        value=f"{доказательства}",
        inline=False
    )
    
    embed.set_footer(text=f"{datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}")
    
    role_mentions = "<@&1245655012760092705> <@&1335657685940572253> <@&1246113710255374336>"
    
    try:
        await interaction.response.send_message(content=role_mentions, embed=embed)
    except Exception as e:
        print(f"Ошибка при отправке сообщения: {e}")
        await interaction.response.send_message(
            "❌ Произошла ошибка при создании дела!",
            ephemeral=True
        )

@bot.tree.command(name="кадровый", description="Управление кадровыми изменениями")
@app_commands.describe(
    действие="Выберите действие",
    сотрудник="Участник сервера",
    имя_фамилия="Имя и фамилия бойца (только для принятия)",
    статик="Статик бойца (6 цифр, формат XXX-XXX, только для принятия)",
    причина="Причина изменени�� (для принятия/увольнения)",
    звание="Выберите звание (для повышения/понижения)",
    подразделение="Выберите подразделение (для перевода)",
    должность="Выберите должность (для назначения)"
)
@app_commands.choices(действие=[
    app_commands.Choice(name="Принят", value="hired"),
    app_commands.Choice(name="Повышен", value="promoted"),
    app_commands.Choice(name="Понижен", value="demoted"),
    app_commands.Choice(name="Уволен", value="fired"),
    app_commands.Choice(name="Переведен", value="transferred"),
    app_commands.Choice(name="Назначить должность", value="position")
])
@app_commands.choices(звание=[
    app_commands.Choice(name=rank, value=rank) for rank in RANK_HIERARCHY
])
@app_commands.choices(подразделение=[
    app_commands.Choice(name=div, value=div) for div in DIVISIONS
])
@app_commands.choices(должность=[
    app_commands.Choice(name=pos, value=pos) for pos in POSITIONS
])
async def hr_command(
    interaction: discord.Interaction,
    действие: app_commands.Choice[str],
    сотрудник: discord.Member,
    имя_фамилия: Optional[str] = None,
    статик: Optional[str] = None,
    причина: Optional[str] = None,
    звание: Optional[app_commands.Choice[str]] = None,
    подразделение: Optional[app_commands.Choice[str]] = None,
    должность: Optional[app_commands.Choice[str]] = None
):
    if not has_hr_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    action = действие.value
    
    if action == "hired":
        if not имя_фамилия:
            await interaction.response.send_message(
                "❌ Для принятия сотрудника необходимо указать его имя и фамилию!",
                ephemeral=True
            )
            return
        if not статик:
            await interaction.response.send_message(
                "❌ Для принятия бойца необходимо указать его статик (6 цифр, формат XXX-XXX)!",
                ephemeral=True
            )
            return
        if not re.match(r'^\d{3}-\d{3}$', статик):
            await interaction.response.send_message(
                "❌ Неверный формат статика! Используйте 6 цифр в формате XXX-XXX",
                ephemeral=True
            )
            return

    if action == "position":
        if not должность:
            await interaction.response.send_message("❌ Укажите должность!", ephemeral=True)
            return
        
        if not звание:
            await interaction.response.send_message("❌ Укажите звание для назначения на должность!", ephemeral=True)
            return
            
        position = должность.value
        new_rank = звание.value
        
        HRSystem.update_personnel(сотрудник, position=position, rank=new_rank)
        
        # Исправлено: правильное удаление ролей
        for role in сотрудник.roles:
            if role.name in RANK_HIERARCHY:
                await сотрудник.remove_roles(role)
        
        new_role = discord.utils.get(interaction.guild.roles, name=new_rank)
        if new_role:
            await сотрудник.add_roles(new_role)
        
        data = HRSystem.get_personnel(сотрудник)
        full_name = data["name"] if data else сотрудник.display_name
        division = data["division"] if data else "Аккадемия УВД"
        
        try:
            await сотрудник.edit(nick=f"{division} | {full_name}")
        except discord.Forbidden:
            pass
        
        await HRSystem.log_action(
            action="Назначение на должность",
            target=сотрудник,
            executor=interaction.user,
            position=position,
            new_rank=new_rank,
            reason=причина or "Не указана"
        )
        
        await interaction.response.send_message(
            f"✅ {сотрудник.mention} назначен на должность: {position} с званием {new_rank}!",
            ephemeral=True
        )
        return
    
    elif action == "transferred":
        if not подразделение:
            await interaction.response.send_message("❌ Укажите подразделение!", ephemeral=True)
            return
            
        division = подразделение.value
        HRSystem.update_personnel(сотрудник, division=division)
        
        data = HRSystem.get_personnel(сотрудник)
        full_name = data["name"] if data else сотрудник.display_name

        # Исправлено: правильное удаление ролей подразделений
        for role in сотрудник.roles:
            if role.name in DIVISIONS:
                await сотрудник.remove_roles(role)
        
        new_div_role = discord.utils.get(interaction.guild.roles, name=division)
        if new_div_role:
            await сотрудник.add_roles(new_div_role)
        
        try:
            await сотрудник.edit(nick=f"{division} | {full_name}")
        except discord.Forbidden:
            pass
        
        await HRSystem.log_action(
            action="Перевод в другое подразделение",
            target=сотрудник,
            executor=interaction.user,
            division=division,
            reason=причина or "Не указана"
        )
        
        await interaction.response.send_message(
            f"✅ {сотрудник.mention} переведен в {division}!",
            ephemeral=True
        )
        return
    
    elif action in ["promoted", "demoted"]:
        if not звание:
            await interaction.response.send_message("❌ Укажите звание!", ephemeral=True)
            return
            
        new_rank = звание.value
        
        personnel_data = HRSystem.get_personnel(сотрудник)
        if not personnel_data:
            await interaction.response.send_message("❌ Сотрудник не найден в базе данных!", ephemeral=True)
            return
            
        current_rank = personnel_data.get("rank", "Рядовой")
        
        try:
            current_index = RANK_HIERARCHY.index(current_rank)
            new_index = RANK_HIERARCHY.index(new_rank)
        except ValueError:
            await interaction.response.send_message("❌ Ошибка в иерархии званий!", ephemeral=True)
            return
        
        if action == "promoted":
            if new_index <= current_index:
                await interaction.response.send_message(
                    f"❌ Новое звание должно быть выше текущего ({current_rank})!",
                    ephemeral=True
                )
                return
        elif action == "demoted":
            if new_index >= current_index:
                await interaction.response.send_message(
                    f"❌ Новое звание должно быть ниже текущего ({current_rank})!",
                    ephemeral=True
                )
                return
        
        # Исправлено: правильное удаление ролей
        for role in сотрудник.roles:
            if role.name in RANK_HIERARCHY:
                await сотрудник.remove_roles(role)
        
        new_role = discord.utils.get(interaction.guild.roles, name=new_rank)
        if new_role:
            await сотрудник.add_roles(new_role)
        
        HRSystem.update_personnel(сотрудник, rank=new_rank)
        
        data = HRSystem.get_personnel(сотрудник)
        full_name = data["name"] if data else сотрудник.display_name
        division = data["division"] if data else "Аккадемия УВД"
        
        try:
            await сотрудник.edit(nick=f"{division} | {full_name}")
        except discord.Forbidden:
            pass
        
        await HRSystem.log_action(
            action=f"{'Повышение' if action == 'promoted' else 'Понижение'} в звании",
            target=сотрудник,
            executor=interaction.user,
            old_rank=current_rank,
            new_rank=new_rank,
            reason=причина or "Не указана"
        )
        
        await interaction.response.send_message(
            f"✅ {сотрудник.mention} {'повышен' if action == 'promoted' else 'понижен'} до {new_rank}!",
            ephemeral=True
        )
        return
    
    await process_hr_action(interaction, action, сотрудник, имя_фамилия, причина, статик)

async def process_hr_action(
    interaction: discord.Interaction, 
    action: str, 
    member: discord.Member,
    full_name: str = None,
    reason: str = None,
    static: str = None
):
    executor = interaction.user
    
    try:
        if action == "hired":
            if not reason:
                await interaction.response.send_message("❌ Укажите причину принятия!", ephemeral=True)
                return
            
            if not full_name:
                await interaction.response.send_message("❌ Укажите имя и фамилию сотрудника!", ephemeral=True)
                return
            
            full_name = ' '.join(full_name.split())
            
            recruit_role = discord.utils.get(interaction.guild.roles, name="Управление внутренних дел")
            soldier_role = discord.utils.get(interaction.guild.roles, name="Рядовой Полиции")
            va_role = discord.utils.get(interaction.guild.roles, name="Аккадемия УВД")
            
            if recruit_role:
                await member.add_roles(recruit_role)
            if soldier_role:
                await member.add_roles(soldier_role)
            if va_role:
                await member.add_roles(va_role)
            
            try:
                await member.edit(nick=f"Курсант | {full_name}")
            except discord.Forbidden:
                pass
            
            HRSystem.add_personnel(member, interaction.user)
            updates = {
                "name": full_name,
                "static": static if static else "XXX-XXX",
                "division": "Аккадемия УВД"
            }
            HRSystem.update_personnel(member, **updates)
            
            await HRSystem.log_action(
                action="Принятие на службу",
                target=member,
                executor=executor,
                division="Аккадемия УВД",
                reason=reason,
                new_rank="Рядовой Полиции"
            )
            
            await interaction.response.send_message(
                f"✅ {member.mention} принят по контракту как {full_name}!",
                ephemeral=True
            )
            
        elif action == "fired":
            if not reason:
                await interaction.response.send_message("❌ Укажите причину увольнения!", ephemeral=True)
                return
            
            roles_to_remove = [role for role in member.roles if role.name != "@everyone"]
            if roles_to_remove:
                await member.remove_roles(*roles_to_remove)
            
            data = HRSystem.get_personnel(member)
            current_name = data["name"] if data else member.display_name
            
            try:
                await member.edit(nick=f"Уволен | {current_name}")
            except discord.Forbidden:
                pass
            
            
            await HRSystem.log_action(
                action="Увольнение",
                target=member,
                executor=executor,
                division=data.get("division", "Не указано") if data else "Не указано",
                reason=reason
            )

            HRSystem.remove_personnel(member)
            
            await interaction.response.send_message(
                f"✅ {member.mention} уволен!",
                ephemeral=True
            )
    
    except Exception as e:
        print(f"Ошибка: {e}")
        await interaction.response.send_message(
            "❌ Произошла ошибка при выполнении команды!",
            ephemeral=True
        )

@bot.tree.command(name="личное_дело", description="Просмотреть личное дело сотрудника")
@app_commands.describe(сотрудник="Участник сервера")
async def personnel_file(interaction: discord.Interaction, сотрудник: discord.Member):
    if not has_hr_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    data = HRSystem.get_personnel(сотрудник)
    if not data:
        await interaction.response.send_message("❌ Сотрудник не найден в базе!", ephemeral=True)
        return
    
    embed = discord.Embed(
        title=f"📂 Личное дело: {data['name']}",
        color=discord.Color.blue()
    )
    
    embed.add_field(name="Подразделение", value=data["division"], inline=True)
    embed.add_field(name="Звание", value=data["rank"], inline=True)
    embed.add_field(name="Должность", value=data["position"] or "Не указана", inline=True)
    embed.add_field(name="Статик", value=data["static"] or "Не указан", inline=True)
    embed.add_field(name="Принят", value=data["join_date"], inline=True)
    embed.add_field(name="Принявший", value=data["recruiter"], inline=True)
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="состав", description="Просмотр состава подразделения")
@app_commands.describe(подразделение="Выберите подразделение")
@app_commands.choices(подразделение=[
    app_commands.Choice(name="Все", value="all"),
    *[app_commands.Choice(name=d, value=d) for d in DIVISIONS]
])
async def personnel_list(interaction: discord.Interaction, подразделение: app_commands.Choice[str]):
    if not has_hr_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    division = подразделение.value if подразделение.value != "all" else None
    personnel = HRSystem.get_all_personnel(division)
    
    if not personnel:
        await interaction.response.send_message("❌ В базе нет сотрудников!", ephemeral=True)
        return
    
    embed = discord.Embed(
        title=f"📋 Состав подразделения: {подразделение.name if division else 'Все'}",
        color=discord.Color.green()
    )
    
    for user_id, data in personnel.items():
        member = interaction.guild.get_member(int(user_id))
        mention = member.mention if member else "❌ Участник не на сервере"
        embed.add_field(
            name=f"{data['name']} ({data['division']})",
            value=f"{mention} | {data['rank']} | {data['position'] or 'Без должности'}",
            inline=False
        )
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="редактировать_сотрудника", description="Редактировать данные сотрудника")
@app_commands.describe(сотрудник="Участник сервера")
async def edit_personnel(interaction: discord.Interaction, сотрудник: discord.Member):
    if not has_hr_permissions(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    await interaction.response.send_modal(EditPersonnelModal(сотрудник))

@bot.tree.command(name="setup", description="Настройка системы заявок")
async def setup(interaction: discord.Interaction):
    if not is_bot_admin(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    dismissal_embed = discord.Embed(
        title="Рапорты на увольнение",
        description="Нажмите на кнопку ниже, чтобы отправить рапорт на увольнение.",
        color=discord.Color.blue()
    )
    dismissal_embed.add_field(
        name="Инструкция",
        value="1. Нажмите на кнопку и заполните открывшуюся форму\n2. Нажмите 'Отправить'\n3. Ваш рапорт будет рассматриваться в течении __24 часов__.",
        inline=False
    )
    dismissal_button = Button(label="Подать рапорт на увольнение", style=discord.ButtonStyle.red, emoji="🚪")
    
    async def dismissal_callback(interaction: discord.Interaction):
        await interaction.response.send_modal(DismissalForm())
    
    dismissal_button.callback = dismissal_callback
    dismissal_view = View()
    dismissal_view.add_item(dismissal_button)
    
    recruitment_embed = discord.Embed(
        title="🎖️ Получение ролей на сервере",
        description="Добро пожаловать! Для получения соответствующих ролей на сервере выберите подходящий вариант ниже.\n"
        "**📋 Важная информация:**\n"
        "> • Одна заявка - подавайте только одну заявку за раз\n"
        "> • Достоверные данные - указывайте только правдивую информацию\n"
        "> • Доказательства - приложите ссылки на подтверждающие документы (если требуется)\n"
        "> • Терпение - дождитесь рассмотрения (у нас есть 24 часа)\n"
        " \n"
        "## ⏰ Время рассмотрения: обычно до 24 часов\n",
        color=discord.Color.green()
    )
    recruitment_embed.add_field(
        name="🪖 Призыв / Экскурсия",
        value="> • Проходите собеседование\n",
        inline=True
    )
    recruitment_embed.set_footer(text="Нажмите на соответствующую кнопку ниже для подачи заявки")
    recruitment_button = Button(label="Собеседование", style=discord.ButtonStyle.green, emoji="📜")
    
    async def recruitment_callback(interaction: discord.Interaction):
        await interaction.response.send_modal(RecruitmentForm())
    
    recruitment_button.callback = recruitment_callback
    recruitment_view = View()
    recruitment_view.add_item(recruitment_button)
    
    channel = interaction.channel
    await channel.send(embed=dismissal_embed, view=dismissal_view)
    await channel.send(embed=recruitment_embed, view=recruitment_view)
    
    await interaction.response.send_message("✅ Система заявок настроена!", ephemeral=True)

@bot.tree.command(name="перезагрузить", description="Горячая перезагрузка бота (только для админов)")
async def reload_bot(interaction: discord.Interaction):
    if not is_bot_admin(interaction.user):
        await interaction.response.send_message("❌ У вас нет прав для этой команды!", ephemeral=True)
        return
    
    await interaction.response.send_message("🔄 Перезагружаю бота...", ephemeral=True)
    
    # Перезагрузка модулей
    modules_to_reload = []
    for module_name in list(sys.modules.keys()):
        if module_name.startswith('discord'):
            modules_to_reload.append(module_name)
    
    for module_name in modules_to_reload:
        try:
            importlib.reload(sys.modules[module_name])
        except:
            pass
    
    # Перезагрузка команд
    try:
        await bot.tree.sync()
        await interaction.followup.send("✅ Команды успешно синхронизированы!", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ Ошибка синхронизации команд: {e}", ephemeral=True)

# Обработчики взаимодействий для настроек
@bot.event
async def on_interaction(interaction: discord.Interaction):
    try:
        if interaction.type == discord.InteractionType.component:
            custom_id = interaction.data.get('custom_id', '')
            
            # Обработка кнопок склада
            if custom_id == "wh_show_cart":
                await show_cart(interaction)
                return
            
            elif custom_id == "wh_send_request":
                await send_warehouse_request(interaction, HRSystem.log_action)
                return
            
            elif custom_id == "wh_clear_cart":
                clear_user_cart(interaction.user.id)
                if interaction.response.is_done():
                    await interaction.followup.send("✅ Корзина очищена!", ephemeral=True)
                else:
                    await interaction.response.send_message("✅ Корзина очищена!", ephemeral=True)
                return
            
            elif custom_id == "wh_back_to_main":
                embed = await create_warehouse_embed()
                view = WarehouseMainView()
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            
            elif custom_id.startswith("wh_approve_"):
                request_id = custom_id.replace("wh_approve_", "")
                await handle_warehouse_approve(interaction, request_id)
                return
            
            elif custom_id.startswith("wh_reject_"):
                request_id = custom_id.replace("wh_reject_", "")
                await handle_warehouse_reject(interaction, request_id)
                return
            
            # Обработка основных кнопок
            elif custom_id == "recruitment_approve":
                await handle_recruitment_approve(interaction)
                return
            
            elif custom_id == "recruitment_reject":
                await handle_recruitment_reject(interaction)
                return
            
            elif custom_id == "dismissal_approve":
                await handle_dismissal_approve(interaction)
                return
            
            elif custom_id == "dismissal_reject":
                await handle_dismissal_reject(interaction)
                return
            
            elif custom_id == "dismissal_delete":
                await handle_dismissal_delete(interaction)
                return
            
            elif custom_id == "confirm_delete":
                try:
                    if not interaction.message.embeds:
                        return
                    
                    embed = interaction.message.embeds[0]
                    if not embed.description:
                        return
                    
                    description = embed.description
                    user_mention = re.search(r'<@(\d+)>', description)
                    
                    if user_mention:
                        user_id = int(user_mention.group(1))
                        await handle_confirm_delete(interaction, user_id)
                    
                except Exception as e:
                    print(f"Ошибка обработки confirm_delete: {e}")
                return
            
            elif custom_id == "cancel_delete":
                try:
                    await interaction.message.delete()
                except:
                    pass
                return
            
            # Обработка кнопок настроек
            elif custom_id == "settings_channels":
                if not is_bot_admin(interaction.user):
                    return
                
                embed = discord.Embed(
                    title="📝 Настройка каналов",
                    description="Выберите канал для настройки:",
                    color=0x2E73F0
                )
                
                settings = load_settings()
                channels = settings["channels"]
                
                embed.add_field(
                    name="📋 Канал заявок",
                    value=f"<#{channels['requests']}>" if channels['requests'] else "Не настроен",
                    inline=True
                )
                embed.add_field(
                    name="📊 Канал логов",
                    value=f"<#{channels['logs']}>" if channels['logs'] else "Не настроен",
                    inline=True
                )
                embed.add_field(
                    name="🔄 Канал статусов",
                    value=f"<#{channels['status']}>" if channels['status'] else "Не настроен",
                    inline=True
                )
                
                view = ChannelSettingsView()
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            
            elif custom_id == "settings_roles":
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                embed = discord.Embed(
                    title="👑 Настройка ролей",
                    description="Выберите роль для настройки:",
                    color=0x2E73F0
                )
                
                settings = load_settings()
                roles = settings["roles"]
                
                embed.add_field(
                    name="📋 Роль заявок",
                    value=f"<@&{roles['recruitment']}>" if roles['recruitment'] else "Не настроена",
                    inline=True
                )
                embed.add_field(
                    name="👔 Роль кадров",
                    value=f"<@&{roles['hr_management']}>" if roles['hr_management'] else "Не настроена",
                    inline=True
                )
                embed.add_field(
                    name="🚪 Роль увольнений",
                    value=f"<@&{roles['dismissal']}>" if roles['dismissal'] else "Не настроена",
                    inline=True
                )
                
                view = RoleSettingsView()
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            
            elif custom_id == "settings_admins":
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                embed = discord.Embed(
                    title="⚙️ Управление админами",
                    description="Управление администраторами бота:",
                    color=0x2E73F0
                )
                
                settings = load_settings()
                admins = settings["admins"]
                
                admin_list = "\n".join([f"<@{admin_id}>" for admin_id in admins]) if admins else "Нет администраторов"
                embed.add_field(name="Текущие администраторы:", value=admin_list, inline=False)
                
                view = AdminManagementView()
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            
            elif custom_id == "settings_moderators":
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                embed = discord.Embed(
                    title="🛠️ Управление модераторов",
                    description="Управление модераторами бота:",
                    color=0x2E73F0
                )
                
                settings = load_settings()
                moderators = settings["moderators"]
                
                mod_list = "\n".join([f"<@{mod_id}>" for mod_id in moderators]) if moderators else "Нет модераторов"
                embed.add_field(name="Текущие модераторы:", value=mod_list, inline=False)
                
                view = ModeratorManagementView()
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                return
            
            elif custom_id == "settings_reload":
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                await reload_bot(interaction)
                return
            
            elif custom_id == "settings_back":
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                embed = discord.Embed(
                    title="⚙️ Панель управления ботом",
                    description="Выберите раздел для настройки:",
                    color=0x2E73F0
                )
                
                embed.add_field(
                    name="📝 Настройка каналов",
                    value="Настройка каналов для заявок, логов и статусов",
                    inline=False
                )
                
                embed.add_field(
                    name="👑 Настройка ролей",
                    value="Настройка ролей для доступа к различным функциям",
                    inline=False
                )
                
                embed.add_field(
                    name="⚙️ Управление админами",
                    value="Добавление и удаление администраторов бота",
                    inline=False
                )
                
                embed.add_field(
                    name="🛠️ Управление модераторами",
                    value="Добавление и удаление модераторов бота",
                    inline=False
                )
                
                embed.add_field(
                    name="🔄 Перезагрузка",
                    value="Горячая перезагрузка бота",
                    inline=False
                )
                
                view = SettingsView()
                await interaction.response.edit_message(embed=embed, view=view)
                return
            
            # Обработка настройки каналов
            elif custom_id.startswith("channel_"):
                if not is_bot_admin(interaction.user):
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                channel_type = custom_id.split("_")[1]
                channel_names = {
                    "requests": "канал заявок",
                    "logs": "канал логов",
                    "status": "канал статусов"
                }
                
                if interaction.response.is_done():
                    await interaction.followup.send(
                        f"📝 Укажите ID канала для {channel_names[channel_type]} или упомяните канал:",
                        ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        f"📝 Укажите ID канала для {channel_names[channel_type]} или упомяните канал:",
                        ephemeral=True
                    )
                
                def check(m):
                    return m.author == interaction.user and m.channel == interaction.channel
                
                try:
                    msg = await bot.wait_for('message', check=check, timeout=60.0)
                    
                    channel_id = None
                    if msg.channel_mentions:
                        channel_id = msg.channel_mentions[0].id
                    else:
                        try:
                            channel_id = int(msg.content.strip().replace('<#', '').replace('>', ''))
                        except ValueError:
                            if interaction.response.is_done():
                                await interaction.followup.send("❌ Неверный формат ID канала!", ephemeral=True)
                            else:
                                await interaction.response.send_message("❌ Неверный формат ID канала!", ephemeral=True)
                            return
                    
                    settings = load_settings()
                    settings["channels"][channel_type] = channel_id
                    save_settings(settings)
                    
                    if interaction.response.is_done():
                        await interaction.followup.send(
                            f"✅ {channel_names[channel_type].capitalize()} успешно установлен на <#{channel_id}>!",
                            ephemeral=True
                        )
                    else:
                        await interaction.response.send_message(
                            f"✅ {channel_names[channel_type].capitalize()} успешно установлен на <#{channel_id}>!",
                            ephemeral=True
                        )
                    
                except TimeoutError:
                    if interaction.response.is_done():
                        await interaction.followup.send("❌ Время ожидания истекло!", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ Время ожидания истекло!", ephemeral=True)
                return
            
            # Обработка управления админами
            elif custom_id.startswith("admin_"):
                if not is_bot_admin(interaction.user):
                    await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                action = custom_id.split("_")[1]
                settings = load_settings()
                
                if action == "add":
                    await interaction.response.send_message(
                        "👤 Укажите ID пользователя для добавления в администраторы или упомяните пользователя:",
                        ephemeral=True
                    )
                    
                    def check(m):
                        return m.author == interaction.user and m.channel == interaction.channel
                    
                    try:
                        msg = await bot.wait_for('message', check=check, timeout=60.0)
                        
                        user_id = None
                        # Попытка извлечь ID из упоминания
                        if msg.mentions:
                            user_id = msg.mentions[0].id
                        else:
                            # Попытка извлечь числовой ID
                            try:
                                user_id = int(msg.content.strip().replace('<@', '').replace('>', ''))
                            except ValueError:
                                await interaction.followup.send("❌ Неверный формат ID пользователя!", ephemeral=True)
                                return
                        
                        if user_id in settings["admins"]:
                            await interaction.followup.send("❌ Этот пользователь уже является администратором!", ephemeral=True)
                            return
                        
                        settings["admins"].append(user_id)
                        save_settings(settings)
                        
                        await interaction.followup.send(
                            f"✅ Пользователь <@{user_id}> успешно добавлен в администраторы!",
                            ephemeral=True
                        )
                        
                    except TimeoutError:
                        await interaction.followup.send("❌ Время ожидания истекло!", ephemeral=True)
                
                elif action == "remove":
                    if not settings["admins"]:
                        await interaction.response.send_message("❌ Нет администраторов для удаления!", ephemeral=True)
                        return
                    
                    admin_list = "\n".join([f"{i+1}. <@{admin_id}>" for i, admin_id in enumerate(settings["admins"])])
                    
                    embed = discord.Embed(
                        title="🗑️ Удаление администратора",
                        description="Выберите номер администратора для удаления:",
                        color=discord.Color.blue()
                    )
                    embed.add_field(name="Текущие администраторы:", value=admin_list, inline=False)
                    
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                    
                    def check(m):
                        return m.author == interaction.user and m.channel == interaction.channel
                    
                    try:
                        msg = await bot.wait_for('message', check=check, timeout=60.0)
                        
                        try:
                            index = int(msg.content.strip()) - 1
                            if index < 0 or index >= len(settings["admins"]):
                                await interaction.followup.send("❌ Неверный номер администратора!", ephemeral=True)
                                return
                            
                            removed_admin = settings["admins"].pop(index)
                            save_settings(settings)
                            
                            await interaction.followup.send(
                                f"✅ Администратор <@{removed_admin}> успешно удален!",
                                ephemeral=True
                            )
                            
                        except ValueError:
                            await interaction.followup.send("❌ Введите номер администратора!", ephemeral=True)
                            
                    except TimeoutError:
                        await interaction.followup.send("❌ Время ожидания истекло!", ephemeral=True)
                
                elif action == "list":
                    admins = settings["admins"]
                    admin_list = "\n".join([f"<@{admin_id}>" for admin_id in admins]) if admins else "Нет администраторов"
                    
                    embed = discord.Embed(
                        title="📋 Список администраторов",
                        description=admin_list,
                        color=discord.Color.blue()
                    )
                    
                    await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Обработка управления модераторами
            elif custom_id.startswith("mod_"):
                if not is_bot_admin(interaction.user):
                    await interaction.response.send_message("❌ У вас нет прав для этой настройки!", ephemeral=True)
                    return
                
                action = custom_id.split("_")[1]
                settings = load_settings()
                
                if action == "add":
                    await interaction.response.send_message(
                        "👤 Укажите ID пользователя для добавления в модераторы или упомяните пользователя:",
                        ephemeral=True
                    )
                    
                    def check(m):
                        return m.author == interaction.user and m.channel == interaction.channel
                    
                    try:
                        msg = await bot.wait_for('message', check=check, timeout=60.0)
                        
                        user_id = None
                        # Попытка извлечь ID из упоминания
                        if msg.mentions:
                            user_id = msg.mentions[0].id
                        else:
                            # Попытка извлечь числовой ID
                            try:
                                user_id = int(msg.content.strip().replace('<@', '').replace('>', ''))
                            except ValueError:
                                await interaction.followup.send("❌ Неверный формат ID пользователя!", ephemeral=True)
                                return
                        
                        if user_id in settings["moderators"]:
                            await interaction.followup.send("❌ Этот пользователь уже является модератором!", ephemeral=True)
                            return
                        
                        settings["moderators"].append(user_id)
                        save_settings(settings)
                        
                        await interaction.followup.send(
                            f"✅ Пользователь <@{user_id}> успешно добавлен в модераторы!",
                            ephemeral=True
                        )
                        
                    except TimeoutError:
                        await interaction.followup.send("❌ Время ожидания истекло!", ephemeral=True)
                
                elif action == "remove":
                    if not settings["moderators"]:
                        await interaction.response.send_message("❌ Нет модераторов для удаления!", ephemeral=True)
                        return
                    
                    mod_list = "\n".join([f"{i+1}. <@{mod_id}>" for i, mod_id in enumerate(settings["moderators"])])
                    
                    embed = discord.Embed(
                        title="🗑️ Удаление модератора",
                        description="Выберите номер модератора для удаления:",
                        color=discord.Color.blue()
                    )
                    embed.add_field(name="Текущие модераторы:", value=mod_list, inline=False)
                    
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                    
                    def check(m):
                        return m.author == interaction.user and m.channel == interaction.channel
                    
                    try:
                        msg = await bot.wait_for('message', check=check, timeout=60.0)
                        
                        try:
                            index = int(msg.content.strip()) - 1
                            if index < 0 or index >= len(settings["moderators"]):
                                await interaction.followup.send("❌ Неверный номер модератора!", ephemeral=True)
                                return
                            
                            removed_mod = settings["moderators"].pop(index)
                            save_settings(settings)
                            
                            await interaction.followup.send(
                                f"✅ Модератор <@{removed_mod}> успешно удален!",
                                ephemeral=True
                            )
                            
                        except ValueError:
                            await interaction.followup.send("❌ Введите номер модератора!", ephemeral=True)
                            
                    except TimeoutError:
                        await interaction.followup.send("❌ Время ожидания истекло!", ephemeral=True)
                
                elif action == "list":
                    moderators = settings["moderators"]
                    mod_list = "\n".join([f"<@{mod_id}>" for mod_id in moderators]) if moderators else "Нет модераторов"
                    
                    embed = discord.Embed(
                        title="📋 Список модераторов",
                        description=mod_list,
                        color=discord.Color.blue()
                    )
                    
                    await interaction.response.send_message(embed=embed, ephemeral=True)
    
    except Exception as e:
        print(f"Общая ошибка в on_interaction: {e}")
        print(traceback.format_exc())


@bot.event
async def on_ready():
    print(f'Бот {bot.user.name} готов к службе!')
    await bot.change_presence(activity=discord.Game(name="УВД"))
    try:
        synced = await bot.tree.sync()
        print(f"Синхронизировано {len(synced)} команд")
    except Exception as e:
        print(f"Ошибка синхронизации команд: {e}")

bot.run('MTQwMTI3MTUwODY1NTAxNzk5NA.Gk2hBf.MTOUnFkXDcIp8ACc6kQk_dDP4L6iHNvH_M9nEE')