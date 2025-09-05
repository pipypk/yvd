import discord
from discord.ui import Button, View, Modal, TextInput, Select
import datetime
import json
import os
import re

from typing import Optional, Dict, List

# Константы для системы склада
WAREHOUSE_SETTINGS_FILE = "warehouse_settings.json"
WAREHOUSE_DATA_FILE = "warehouse_data.json"

# Категории склада
WAREHOUSE_CATEGORIES = {
    "weapon": {"name": "🔫 Оружие", "description": "стрелковое вооружение", "emoji": "🔫", "max_limit": 3},
    "armor": {"name": "🦺 Бронежилеты", "description": "защитное снаряжение", "emoji": "🦺", "max_limit": 15},
    "meds": {"name": "💊 Медикаменты", "description": "аптечки, обезболивающие, дефибрилляторы", "emoji": "💊", "max_limit": 20},
    "other": {"name": "📦 Другое", "description": "материалы, патроны, спецоборудование", "emoji": "📦", "max_limit": 1000}
}

# Предметы по категориям
WAREHOUSE_ITEMS = {
    "weapon": [
        {"id": "ak47", "name": "АК-47", "emoji": "🔫"},
        {"id": "m4", "name": "M4A1", "emoji": "🔫"},
        {"id": "sniper", "name": "Снайперская винтовка", "emoji": "🔫"},
        {"id": "shotgun", "name": "Дробовик", "emoji": "🔫"},
        {"id": "pistol", "name": "Пистолет", "emoji": "🔫"}
    ],
    "armor": [
        {"id": "light_armor", "name": "Лёгкий бронежилет", "emoji": "🦺"},
        {"id": "heavy_armor", "name": "Тяжёлый бронежилет", "emoji": "🦺"},
        {"id": "tactical_vest", "name": "Тактический жилет", "emoji": "🦺"},
        {"id": "helmet", "name": "Шлем", "emoji": "🦺"}
    ],
    "meds": [
        {"id": "first_aid", "name": "Армейская аптечка", "emoji": "💊"},
        {"id": "bandage", "name": "Бинт", "emoji": "💊"},
        {"id": "painkillers", "name": "Обезболивающее", "emoji": "💊"},
        {"id": "defibrillator", "name": "Дефибриллятор", "emoji": "💊"}
    ],
    "other": [
        {"id": "ammo", "name": "Патроны", "emoji": "📦"},
        {"id": "materials", "name": "Материалы", "emoji": "📦"},
        {"id": "tools", "name": "Инструменты", "emoji": "📦"},
        {"id": "electronics", "name": "Электроника", "emoji": "📦"}
    ]
}

# Функции для работы с настройками склада
def load_warehouse_settings():
    if not os.path.exists(WAREHOUSE_SETTINGS_FILE):
        default_settings = {
            "channels": {
                "warehouse_requests": 1401272012185276599,
                "warehouse_applications": 1401272012185276599,
                "warehouse_audit": 1401272012185276599
            },
            "roles": {
                "warehouse_access": None,
                "warehouse_management": None
            },
            "cooldown": 6
        }
        with open(WAREHOUSE_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(default_settings, f, ensure_ascii=False, indent=4)
        return default_settings
    
    try:
        with open(WAREHOUSE_SETTINGS_FILE, "r", encoding="utf-8") as f:
            content = f.read()
            if not content.strip():
                return load_warehouse_settings()
            return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError):
        return load_warehouse_settings()

def save_warehouse_settings(settings):
    temp_file = WAREHOUSE_SETTINGS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=4)
    
    if os.path.exists(WAREHOUSE_SETTINGS_FILE):
        os.replace(temp_file, WAREHOUSE_SETTINGS_FILE)
    else:
        os.rename(temp_file, WAREHOUSE_SETTINGS_FILE)

# Функции для работы с данными склада
def load_warehouse_data():
    if not os.path.exists(WAREHOUSE_DATA_FILE):
        with open(WAREHOUSE_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"requests": {}, "cooldowns": {}, "carts": {}}, f)
        return {"requests": {}, "cooldowns": {}, "carts": {}}
    
    try:
        with open(WAREHOUSE_DATA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
            if not content.strip():
                return {"requests": {}, "cooldowns": {}, "carts": {}}
            return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError):
        with open(WAREHOUSE_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"requests": {}, "cooldowns": {}, "carts": {}}, f)
        return {"requests": {}, "cooldowns": {}, "carts": {}}

def save_warehouse_data(data):
    temp_file = WAREHOUSE_DATA_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    
    if os.path.exists(WAREHOUSE_DATA_FILE):
        os.replace(temp_file, WAREHOUSE_DATA_FILE)
    else:
        os.rename(temp_file, WAREHOUSE_DATA_FILE)

# Функции для работы с корзиной
def get_user_cart(user_id: int) -> List[Dict]:
    data = load_warehouse_data()
    return data["carts"].get(str(user_id), [])

def save_user_cart(user_id: int, cart: List[Dict]):
    data = load_warehouse_data()
    data["carts"][str(user_id)] = cart
    save_warehouse_data(data)

def clear_user_cart(user_id: int):
    data = load_warehouse_data()
    if str(user_id) in data["carts"]:
        del data["carts"][str(user_id)]
        save_warehouse_data(data)

def add_to_cart(user_id: int, category: str, item_id: str, item_name: str, quantity: int):
    cart = get_user_cart(user_id)
    
    # Проверяем, есть ли уже такой предмет в корзине
    for item in cart:
        if item["category"] == category and item["item_id"] == item_id:
            item["quantity"] += quantity
            save_user_cart(user_id, cart)
            return False  # Предмет уже был в корзине
    
    # Добавляем новый предмет
    cart.append({
        "category": category,
        "item_id": item_id,
        "item_name": item_name,
        "quantity": quantity,
        "added_at": datetime.datetime.now().isoformat()
    })
    
    save_user_cart(user_id, cart)
    return True  # Новый предмет добавлен

def remove_from_cart(user_id: int, index: int):
    cart = get_user_cart(user_id)
    if 0 <= index < len(cart):
        cart.pop(index)
        save_user_cart(user_id, cart)
        return True
    return False

# Функции проверки прав для склада
def has_warehouse_access(member, hr_system):
    settings = load_warehouse_settings()
    access_role_id = settings["roles"].get("warehouse_access")
    
    if access_role_id and any(role.id == access_role_id for role in member.roles):
        return True
    
    personnel_data = hr_system.get_personnel(member)
    if personnel_data:
        rank = personnel_data.get("rank", "")
        rank_hierarchy = [
            "Рядовой Полиции", "Младший сержант Полиции", "Сержант Полиции",
            "Старший сержант Полиции", "Старшина Полиции", "Прапорщик Полиции",
            "Старший Прапорщик Полиции", "Младший Лейтенант Полиции", "Лейтенант Полиции",
            "Старший Лейтенант Полиции", "Капитан Полиции", "Майор Полиции",
            "Подполковник Полиции", "Полковник Полиции", "Генерал-Майор Полиции"
        ]
        
        if rank in rank_hierarchy:
            min_rank_index = rank_hierarchy.index("Сержант Полиции")
            user_rank_index = rank_hierarchy.index(rank)
            return user_rank_index >= min_rank_index
    
    return False

def has_warehouse_management(member, hr_system):
    settings = load_warehouse_settings()
    management_role_id = settings["roles"].get("warehouse_management")
    
    if management_role_id and any(role.id == management_role_id for role in member.roles):
        return True
    
    personnel_data = hr_system.get_personnel(member)
    if personnel_data:
        rank = personnel_data.get("rank", "")
        rank_hierarchy = [
            "Рядовой Полиции", "Младший сержант Полиции", "Сержант Полиции",
            "Старший сержант Полиции", "Старшина Полиции", "Прапорщик Полиции",
            "Старший Прапорщик Полиции", "Младший Лейтенант Полиции", "Лейтенант Полиции",
            "Старший Лейтенант Полиции", "Капитан Полиции", "Майор Полиции",
            "Подполковник Полиции", "Полковник Полиции", "Генерал-Майор Полиции"
        ]
        
        if rank in rank_hierarchy:
            min_rank_index = rank_hierarchy.index("Майор Полиции")
            user_rank_index = rank_hierarchy.index(rank)
            return user_rank_index >= min_rank_index
    
    return False

def check_cooldown(user_id):
    data = load_warehouse_data()
    settings = load_warehouse_settings()
    cooldown_hours = settings.get("cooldown", 6)
    
    if str(user_id) in data["cooldowns"]:
        last_request = datetime.datetime.fromisoformat(data["cooldowns"][str(user_id)])
        now = datetime.datetime.now()
        time_diff = now - last_request
        
        if time_diff.total_seconds() < cooldown_hours * 3600:
            remaining = cooldown_hours * 3600 - time_diff.total_seconds()
            hours = int(remaining // 3600)
            minutes = int((remaining % 3600) // 60)
            return False, f"{hours}ч {minutes}м"
    
    return True, None

def set_cooldown(user_id):
    data = load_warehouse_data()
    data["cooldowns"][str(user_id)] = datetime.datetime.now().isoformat()
    save_warehouse_data(data)

# Модальные окна для склада
class WarehouseItemModal(Modal, title='Добавить в корзину'):
    def __init__(self, item_name: str, category: str, item_id: str):
        super().__init__()
        self.item_name = item_name
        self.category = category
        self.item_id = item_id
        
        self.quantity = TextInput(
            label='Количество',
            placeholder='Введите количество цифрами',
            required=True,
            max_length=4
        )
        
        self.add_item(self.quantity)
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            quantity = int(self.quantity.value)
            if quantity <= 0:
                await interaction.response.send_message("❌ Количество должно быть положительным числом!", ephemeral=True)
                return
            
            # Проверка лимита
            category_info = WAREHOUSE_CATEGORIES.get(self.category)
            if category_info and quantity > category_info["max_limit"]:
                await interaction.response.send_message(
                    f"❌ Максимальное количество для этой категории: {category_info['max_limit']}!",
                    ephemeral=True
                )
                return
            
            # Добавляем в корзину
            is_new = add_to_cart(interaction.user.id, self.category, self.item_id, self.item_name, quantity)
            
            if is_new:
                await interaction.response.send_message(
                    f"✅ {self.item_name} × {quantity} добавлено в корзину!",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    f"✅ Количество {self.item_name} обновлено: × {quantity}",
                    ephemeral=True
                )
            
        except ValueError:
            await interaction.response.send_message("❌ Введите корректное число!", ephemeral=True)

class WarehouseCategorySelect(Select):
    def __init__(self):
        options = []
        for category_id, category_info in WAREHOUSE_CATEGORIES.items():
            options.append(discord.SelectOption(
                label=category_info["name"],
                description=category_info["description"],
                value=category_id,
                emoji=category_info["emoji"]
            ))
        
        super().__init__(
            placeholder="Выберите категорию...",
            min_values=1,
            max_values=1,
            options=options
        )
    
    async def callback(self, interaction: discord.Interaction):
        category = self.values[0]
        if category in WAREHOUSE_ITEMS:
            # Создаем Select для предметов выбранной категории
            item_options = []
            for item in WAREHOUSE_ITEMS[category]:
                item_options.append(discord.SelectOption(
                    label=item["name"],
                    value=f"{category}_{item['id']}",
                    emoji=item["emoji"]
                ))
            
            item_select = WarehouseItemSelect(item_options)
            view = View()
            view.add_item(item_select)
            
            await interaction.response.send_message(
                f"Выберите предмет из категории {WAREHOUSE_CATEGORIES[category]['name']}:",
                view=view,
                ephemeral=True
            )

class WarehouseItemSelect(Select):
    def __init__(self, options):
        super().__init__(
            placeholder="Выберите предмет...",
            min_values=1,
            max_values=1,
            options=options
        )
    
    async def callback(self, interaction: discord.Interaction):
        value = self.values[0]
        category, item_id = value.split("_", 1)
        
        # Находим предмет
        item = None
        for wh_item in WAREHOUSE_ITEMS.get(category, []):
            if wh_item["id"] == item_id:
                item = wh_item
                break
        
        if item:
            modal = WarehouseItemModal(item["name"], category, item_id)
            await interaction.response.send_modal(modal)

# View классы для склада
class WarehouseMainView(View):
    def __init__(self):
        super().__init__(timeout=300)
        
        category_select = WarehouseCategorySelect()
        self.add_item(category_select)
        
        cart_button = Button(label="🛒 Корзина", style=discord.ButtonStyle.primary, custom_id="wh_show_cart")
        self.add_item(cart_button)

class WarehouseCartView(View):
    def __init__(self, cart: List[Dict]):
        super().__init__(timeout=300)
        self.cart = cart
        
        if cart:
            # Создаем Select для удаления предметов
            options = []
            for i, item in enumerate(cart):
                category_info = WAREHOUSE_CATEGORIES.get(item["category"], {})
                options.append(discord.SelectOption(
                    label=f"{item['item_name']} × {item['quantity']}",
                    description=f"Удалить из корзины",
                    value=str(i)
                ))
            
            remove_select = WarehouseRemoveSelect(options)
            self.add_item(remove_select)
            
            send_button = Button(label="📤 Отправить запрос", style=discord.ButtonStyle.green, custom_id="wh_send_request")
            clear_button = Button(label="🗑️ Очистить корзину", style=discord.ButtonStyle.red, custom_id="wh_clear_cart")
            
            self.add_item(send_button)
            self.add_item(clear_button)
        
        back_button = Button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="wh_back_to_main")
        self.add_item(back_button)

class WarehouseRemoveSelect(Select):
    def __init__(self, options):
        super().__init__(
            placeholder="Выберите предмет для удаления...",
            min_values=1,
            max_values=1,
            options=options
        )
    
    async def callback(self, interaction: discord.Interaction):
        index = int(self.values[0])
        cart = get_user_cart(interaction.user.id)
        
        if 0 <= index < len(cart):
            removed_item = cart[index]
            remove_from_cart(interaction.user.id, index)
            
            await interaction.response.send_message(
                f"✅ {removed_item['item_name']} × {removed_item['quantity']} удалено из корзины!",
                ephemeral=True
            )
            
            # Обновляем вид корзины
            await show_cart(interaction)

class WarehouseRequestView(View):
    def __init__(self, request_id: str):
        super().__init__(timeout=None)
        self.request_id = request_id
        
        approve_button = Button(label="Одобрить", style=discord.ButtonStyle.green, emoji="✅", custom_id=f"wh_approve_{request_id}")
        reject_button = Button(label="Отклонить", style=discord.ButtonStyle.red, emoji="❌", custom_id=f"wh_reject_{request_id}")
        
        self.add_item(approve_button)
        self.add_item(reject_button)
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        from bot import has_warehouse_management, HRSystem
        return has_warehouse_management(interaction.user, HRSystem)

# Вспомогательные функции
async def show_cart(interaction: discord.Interaction):
    cart = get_user_cart(interaction.user.id)
    
    if not cart:
        embed = discord.Embed(
            title="🛒 Корзина пуста",
            description="Добавьте предметы через меню выбора категорий.",
            color=0x2E73F0
        )
        view = View()
        back_button = Button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="wh_back_to_main")
        view.add_item(back_button)
        
        # Используем response.send_message вместо followup.send
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        return
    
    embed = discord.Embed(
        title="🛒 Ваша корзина",
        description="Список предметов для запроса:",
        color=0x2E73F0
    )
    
    total_items = 0
    for i, item in enumerate(cart):
        category_info = WAREHOUSE_CATEGORIES.get(item["category"], {})
        embed.add_field(
            name=f"{i+1}. {category_info.get('emoji', '📦')} {item['item_name']}",
            value=f"Количество: × {item['quantity']}",
            inline=False
        )
        total_items += item["quantity"]
    
    embed.set_footer(text=f"Всего предметов: {total_items}")
    
    view = WarehouseCartView(cart)
    
    # Используем response.send_message вместо followup.send
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

async def create_warehouse_embed():
    settings = load_warehouse_settings()
    cooldown = settings.get("cooldown", 6)
    
    embed = discord.Embed(
        title="📦 Запрос складского имущества",
        description="Добро пожаловать в систему склада ВС РФ!\nВыберите категорию складского имущества для запроса.",
        color=0x2E73F0
    )
    
    embed.add_field(
        name="📋 Правила запроса:",
        value="• Кулдаун: 6 часов между запросами\n• Лимиты: в соответствии с должностью/званием\n• Модерация: все запросы проходят проверку\n• Обязательно: указывайте корректные данные",
        inline=False
    )
    
    categories_text = ""
    for category_id, category_info in WAREHOUSE_CATEGORIES.items():
        categories_text += f"{category_info['emoji']} **{category_info['name']}** - {category_info['description']}\n"
    
    embed.add_field(
        name="📦 Доступные категории:",
        value=categories_text,
        inline=False
    )
    
    limits_text = ""
    for category_id, category_info in WAREHOUSE_CATEGORIES.items():
        limits_text += f"• {category_info['name']}: максимум {category_info['max_limit']} единиц\n"
    
    embed.add_field(
        name="⚠️ Ограничения:",
        value=limits_text + "\nТочные лимиты зависят от вашей должности и звания",
        inline=False
    )
    
    embed.add_field(
        name="📢 Информация по складу",
        value="Используйте выпадающие списки для выбора категорий и предметов.\nВсе предметы добавляются в корзину, которую можно просмотреть и отредактировать перед отправкой.",
        inline=False
    )
    
    embed.set_footer(text=f"Склад УВД по ЦАО | Выберите категорию ниже•{datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}")
    
    return embed

async def send_warehouse_request(interaction, log_action_callback=None):
    if log_action_callback:
        await log_action_callback(
            action="Запрос со склада",
            target=interaction.user,
            executor=interaction.user,
            reason=formatted_request
        )
    
    # Проверка кулдауна
    cooldown_check, remaining = check_cooldown(interaction.user.id)
    if not cooldown_check:
        await interaction.response.send_message(
            f"❌ У вас кулдаун! Попробуйте через {remaining}",
            ephemeral=True
        )
        return
    
    # Получение данных пользователя
    personnel_data = HRSystem.get_personnel(interaction.user)
    if not personnel_data:
        await interaction.response.send_message("❌ Ваши данные не найдены в системе!", ephemeral=True)
        return
    
    # Получение корзины
    cart = get_user_cart(interaction.user.id)
    if not cart:
        await interaction.response.send_message("❌ Корзина пуста!", ephemeral=True)
        return
    
    # Создание embed заявки
    settings = load_warehouse_settings()
    applications_channel_id = settings["channels"].get("warehouse_applications")
    if not applications_channel_id:
        await interaction.response.send_message("❌ Канал для заявок не настроен!", ephemeral=True)
        return
    
    applications_channel = interaction.guild.get_channel(applications_channel_id)
    if not applications_channel:
        await interaction.response.send_message("❌ Канал для заявок не найден!", ephemeral=True)
        return
    
    embed = discord.Embed(
        title="📦 Запрос склада",
        color=0x2E73F0,
        timestamp=datetime.datetime.now()
    )
    
    embed.add_field(name="👤 Заявитель", value=f"{interaction.user.mention}", inline=False)
    embed.add_field(name="Имя Фамилия", value=personnel_data["name"], inline=True)
    embed.add_field(name="Статик", value=personnel_data.get("static", "Не указан"), inline=True)
    embed.add_field(name="Подразделение", value=personnel_data["division"], inline=True)
    embed.add_field(name="Должность", value=personnel_data.get("position", "Не указана"), inline=True)
    embed.add_field(name="Звание", value=personnel_data["rank"], inline=True)
    
    # Добавляем запрашиваемые предметы
    items_text = ""
    for item in cart:
        category_info = WAREHOUSE_CATEGORIES.get(item["category"], {})
        items_text += f"{category_info.get('emoji', '📦')} {item['item_name']} × {item['quantity']}\n"
    
    embed.add_field(
        name=f"📋 Запрашиваемые предметы ({len(cart)} поз.)",
        value=items_text,
        inline=False
    )
    
    # Генерация ID запроса
    request_id = f"{interaction.user.id}_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    # Сохранение запроса
    data = load_warehouse_data()
    data["requests"][request_id] = {
        "user_id": interaction.user.id,
        "user_name": personnel_data["name"],
        "user_static": personnel_data.get("static", ""),
        "division": personnel_data["division"],
        "position": personnel_data.get("position", ""),
        "rank": personnel_data["rank"],
        "items": cart,
        "status": "pending",
        "timestamp": datetime.datetime.now().isoformat()
    }
    save_warehouse_data(data)
    
    # Установка кулдауна и очистка корзины
    set_cooldown(interaction.user.id)
    clear_user_cart(interaction.user.id)
    
    # Отправка заявки
    view = WarehouseRequestView(request_id)
    await applications_channel.send(embed=embed, view=view)
    
    await interaction.response.send_message(
        "✅ Ваш запрос отправлен на рассмотрение! Корзина очищена.",
        ephemeral=True
    )

async def handle_warehouse_approve(interaction: discord.Interaction, request_id: str):
    from main import HRSystem, has_warehouse_management
    
    if not has_warehouse_management(interaction.user, HRSystem):
        if interaction.response.is_done():
            await interaction.followup.send("❌ У вас нет прав для одобрения запросов!", ephemeral=True)
        else:
            await interaction.response.send_message("❌ У вас нет прав для одобрения запросов!", ephemeral=True)
        return
    
    data = load_warehouse_data()
    if request_id not in data["requests"]:
        if interaction.response.is_done():
            await interaction.followup.send("❌ Запрос не найден!", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Запрос не найден!", ephemeral=True)
        return
    
    request = data["requests"][request_id]
    request["status"] = "approved"
    request["approved_by"] = interaction.user.id
    request["approved_at"] = datetime.datetime.now().isoformat()
    
    save_warehouse_data(data)
    
    # Обновление сообщения
    embed = interaction.message.embeds[0]
    embed.color = 0x00FF00
    embed.add_field(
        name="✅ Одобрено",
        value=f"Одобрил: {interaction.user.mention}\nВремя: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}",
        inline=False
    )
    
    await interaction.message.edit(embed=embed, view=None)
    
    # Отправка в аудит
    settings = load_warehouse_settings()
    audit_channel_id = settings["channels"].get("warehouse_audit")
    if audit_channel_id:
        audit_channel = interaction.guild.get_channel(audit_channel_id)
        if audit_channel:
            audit_embed = discord.Embed(
                title="📋 Аудит выдачи склада",
                color=0x2E73F0,
                timestamp=datetime.datetime.now()
            )
            
            audit_embed.add_field(name="👤 Выдал", value=interaction.user.mention, inline=True)
            audit_embed.add_field(name="👥 Получил", value=f"<@{request['user_id']}>", inline=True)
            
            items_text = ""
            for item in request["items"]:
                category_info = WAREHOUSE_CATEGORIES.get(item["category"], {})
                items_text += f"{category_info.get('emoji', '📦')} {item['item_name']} × {item['quantity']}\n"
            
            audit_embed.add_field(
                name="📦 Предметы",
                value=items_text,
                inline=False
            )
            
            audit_embed.add_field(
                name="🔗 Ссылка/Причина",
                value=f"[Ссылка на заявку]({interaction.message.jump_url})",
                inline=True
            )
            
            audit_embed.add_field(
                name="💬 Комментарий",
                value="Автоматическая запись при одобрении заявки",
                inline=True
            )
            
            audit_embed.set_footer(text=f"ID аудитора: {interaction.user.id}•{datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}")
            
            await audit_channel.send(embed=audit_embed)
    
    if interaction.response.is_done():
        await interaction.followup.send("✅ Запрос одобрен!", ephemeral=True)
    else:
        await interaction.response.send_message("✅ Запрос одобрен!", ephemeral=True)

async def handle_warehouse_reject(interaction: discord.Interaction, request_id: str):
    from bot import HRSystem, has_warehouse_management
    
    if not has_warehouse_management(interaction.user, HRSystem):
        await interaction.response.send_message("❌ У вас нет прав для отклонения запросов!", ephemeral=True)
        return
    
    data = load_warehouse_data()
    if request_id not in data["requests"]:
        await interaction.response.send_message("❌ Запрос не найден!", ephemeral=True)
        return
    
    request = data["requests"][request_id]
    request["status"] = "rejected"
    request["rejected_by"] = interaction.user.id
    request["rejected_at"] = datetime.datetime.now().isoformat()
    
    save_warehouse_data(data)
    
    # Обновление сообщения
    embed = interaction.message.embeds[0]
    embed.color = 0xFF0000
    embed.add_field(
        name="❌ Отклонено",
        value=f"Отклонил: {interaction.user.mention}\nВремя: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}",
        inline=False
    )
    
    await interaction.message.edit(embed=embed, view=None)
    await interaction.response.send_message("✅ Запрос отклонен!", ephemeral=True)