import os
import uuid
import allure
import pytest
import requests
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

load_dotenv()

BASE_URL = os.getenv("YOUGILE_BASE_URL")
TOKEN = os.getenv("YOUGILE_TOKEN")
OWNER_ID = os.getenv(
    "YOUGILE_OWNER_ID", "81dd5eab-30c0-4905-a16a-e03e818b0204"
)
ADMIN_ID = os.getenv(
    "YOUGILE_ADMIN_ID", "0a479590-f0e1-4f9f-8ced-0d2d2a8d3561"
)
UI_URL = os.getenv("YOUGILE_UI_URL", "https://yougile.com")
LOGIN = os.getenv("YOUGILE_LOGIN")
PASSWORD = os.getenv("YOUGILE_PASSWORD")
COLUMN_ID = os.getenv("YOUGILE_COLUMN_ID")

if not all([BASE_URL, TOKEN]):
    raise RuntimeError("Не хватает переменных окружения. Проверьте файл .env")


#                      ФИКСТУРЫ (API)
@pytest.fixture(scope="session")
def api_headers():
    """Заголовок авторизации с токеном из .env."""
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TOKEN}",
    }


@pytest.fixture
def created_group_chat(api_headers):
    """Создает уникальный групповой чат до теста и удаляет его после."""
    chat_title = f"AutoChat_{uuid.uuid4().hex[:6]}"
    payload = {
        "title": chat_title,
        "users": {OWNER_ID: {"notified": True}, ADMIN_ID: {"notified": False}},
        "userRoleMap": {OWNER_ID: "owner", ADMIN_ID: "admin"},
        "roleConfigMap": {
            "admin": {
                "editProperties": True,
                "editAdmins": True,
                "editUsers": True,
                "sendMessages": True,
                "removeMessages": True,
            },
            "user": {
                "editProperties": False,
                "editAdmins": False,
                "editUsers": True,
                "sendMessages": True,
                "removeMessages": False,
            },
        },
    }
    resp = requests.post(
        f"{BASE_URL}/group-chats", json=payload, headers=api_headers
    )
    assert resp.status_code == 201, (
        f"Ошибка создания чата в фикстуре: {resp.text}"
    )
    chat_id = resp.json()["id"]

    yield {"id": chat_id, "title": chat_title}

    requests.put(
        f"{BASE_URL}/group-chats/{chat_id}",
        json={"deleted": True},
        headers=api_headers,
    )


@pytest.fixture
def created_task(api_headers):
    """Создает задачу прямо в открытой рабочей колонке
    и удаляет после теста."""
    if not COLUMN_ID:
        raise RuntimeError("Укажите YOUGILE_COLUMN_ID в файле .env")

    task_title = f"Задача_{uuid.uuid4().hex[:6]}"
    resp = requests.post(
        url=f"{BASE_URL}/tasks",
        headers=api_headers,
        json={"title": task_title, "columnId": COLUMN_ID},
    )
    assert resp.status_code == 201, f"Ошибка создания задачи: {resp.text}"
    tid = resp.json()["id"]

    yield {"id": tid, "title": task_title}

    requests.put(
        url=f"{BASE_URL}/tasks/{tid}",
        headers=api_headers,
        json={"deleted": True},
    )


#                      ФИКСТУРЫ (UI)
@pytest.fixture
def driver():
    browser = webdriver.Chrome()
    browser.maximize_window()
    yield browser
    browser.quit()


@pytest.fixture
def authorized_driver(driver):
    """Авторизуется в веб-интерфейсе YouGile
    и открывает нужную компанию/проект."""
    if not all([LOGIN, PASSWORD]):
        raise RuntimeError(
            "Для UI-тестов укажите YOUGILE_LOGIN и YOUGILE_PASSWORD в .env"
        )

    driver.get(UI_URL)
    wait = WebDriverWait(driver, 15)

    email_input = wait.until(
        EC.visibility_of_element_located(
            (
                By.CSS_SELECTOR,
                "input[type='email'], input[placeholder*='mail']",
            )
        )
    )
    email_input.clear()
    email_input.send_keys(LOGIN)

    pass_input = driver.find_element(By.CSS_SELECTOR, "input[type='password']")
    pass_input.clear()
    pass_input.send_keys(PASSWORD)

    login_btn = wait.until(
        EC.element_to_be_clickable(
            (By.XPATH, "//div[@role='button'][.//div[text()='Войти']]")
        )
    )
    login_btn.click()

    # Ждем завершения авторизации и загрузки интерфейса
    wait.until(
        EC.visibility_of_element_located(
            (By.XPATH, "//*[text()='Личные чаты']")
        )
    )

    # Повторно открываем прямой URL компании/проекта уже будучи авторизованным
    driver.get(UI_URL)
    wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "[data-testid='link-button-new']")
        )
    )
    return driver


#                         API ТЕСТЫ
@allure.feature("Групповые чаты (API)")
@allure.title("ТС-1: Получение списка групповых чатов")
def test_api_get_group_chats(api_headers):
    with allure.step("Отправить GET /api-v2/group-chats"):
        response = requests.get(f"{BASE_URL}/group-chats", headers=api_headers)

    with allure.step(
        "Проверить статус 200, время ответа (< 2 с) и структуру пагинации"
    ):
        assert response.status_code == 200
        assert response.elapsed.total_seconds() < 2.0
        body = response.json()
        assert "paging" in body
        assert body["paging"]["limit"] == 50
        assert isinstance(body["content"], list)


@allure.feature("Групповые чаты (API)")
@allure.title(
    "ТС-2: Создание группового чата с валидными обязательными полями"
)
def test_api_create_group_chat_valid(api_headers):
    chat_title = f"Мой тестовый чат {uuid.uuid4().hex[:6]}"
    payload = {
        "title": chat_title,
        "users": {OWNER_ID: {"notified": True}, ADMIN_ID: {"notified": False}},
        "userRoleMap": {OWNER_ID: "owner", ADMIN_ID: "admin"},
        "roleConfigMap": {
            "admin": {
                "editProperties": True,
                "editAdmins": True,
                "editUsers": True,
                "sendMessages": True,
                "removeMessages": True,
            },
            "user": {
                "editProperties": False,
                "editAdmins": False,
                "editUsers": True,
                "sendMessages": True,
                "removeMessages": False,
            },
        },
    }

    with allure.step("Шаг 1: Создать чат через POST /api-v2/group-chats"):
        create_res = requests.post(
            f"{BASE_URL}/group-chats", json=payload, headers=api_headers
        )
        assert create_res.status_code == 201
        assert create_res.elapsed.total_seconds() < 2.0
        chat_id = create_res.json()["id"]

    try:
        with allure.step(
            "Шаг 2: Проверить созданный чат через GET /api-v2/group-chats/{id}"
        ):
            get_res = requests.get(
                f"{BASE_URL}/group-chats/{chat_id}", headers=api_headers
            )
            assert get_res.status_code == 200
            data = get_res.json()
            assert data["title"] == chat_title
            assert data["userRoleMap"] == payload["userRoleMap"]
    finally:
        requests.put(
            f"{BASE_URL}/group-chats/{chat_id}",
            json={"deleted": True},
            headers=api_headers,
        )


@allure.feature("Групповые чаты (API)")
@allure.title("ТС-3: Изменение названия чата")
def test_api_update_group_chat_title(api_headers, created_group_chat):
    chat_id = created_group_chat["id"]
    new_title = f"Аналитика - рабочий чат {uuid.uuid4().hex[:6]}"

    with allure.step(
        "Шаг 1: Обновить название чата через PUT /api-v2/group-chats/{id}"
    ):
        put_res = requests.put(
            f"{BASE_URL}/group-chats/{chat_id}",
            json={"title": new_title},
            headers=api_headers,
        )
        assert put_res.status_code == 200
        assert put_res.elapsed.total_seconds() < 2.0
        assert put_res.json()["id"] == chat_id

    with allure.step(
        """Шаг 2: Проверить сохранение названия через
         GET /api-v2/group-chats/{id}"""
    ):
        get_res = requests.get(
            f"{BASE_URL}/group-chats/{chat_id}", headers=api_headers
        )
        assert get_res.status_code == 200
        assert get_res.json()["title"] == new_title


@allure.feature("Групповые чаты (API)")
@allure.title("ТС-4: Получение списка чатов без API-ключа")
def test_api_get_group_chats_unauthorized():
    with allure.step("Отправить GET без заголовка Authorization"):
        response = requests.get(
            f"{BASE_URL}/group-chats",
            headers={"Content-Type": "application/json"},
        )

    with allure.step("Проверить статус 401 Unauthorized"):
        assert response.status_code == 401
        assert "message" in response.json()


@allure.feature("Групповые чаты (API)")
@allure.title("ТС-5: Создание группового чата без названия")
def test_api_create_group_chat_empty_title(api_headers):
    payload = {
        "title": "",
        "users": {OWNER_ID: {"notified": True}},
        "userRoleMap": {OWNER_ID: "owner"},
    }

    with allure.step("Отправить POST с пустым полем title"):
        response = requests.post(
            f"{BASE_URL}/group-chats", json=payload, headers=api_headers
        )

    with allure.step("Проверить статус 400 Bad Request и текст ошибки"):
        assert response.status_code == 400
        assert "title should not be empty" in str(
            response.json().get("message", "")
        )


#                         UI ТЕСТЫ
@allure.feature("Задачи (UI)")
@allure.title(
    "TC-01: Создание новой задачи в колонке через форму быстрого добавления"
)
def test_ui_create_task_quick_form(authorized_driver):
    driver = authorized_driver
    wait = WebDriverWait(driver, 10)
    task_name = f"Новая задача {uuid.uuid4().hex[:6]}"

    with allure.step(
        "Нажать '+ Добавить задачу', ввести название и нажать Enter"
    ):
        add_btn = wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//*[@data-testid='link-button-new' "
                    "and contains(., 'Добавить задачу')]",
                )
            )
        )

        add_btn.click()

        title_input = wait.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "[data-testid='board-task-input-name']")
            )
        )
        title_input.click()
        title_input.send_keys(task_name)
        title_input.send_keys(Keys.ENTER)

    with allure.step("Проверить, что задача отображается в колонке"):
        created_task = wait.until(
            EC.visibility_of_element_located(
                (
                    By.XPATH,
                    f"//div[contains(., '{task_name}') "
                    f"and not(.//div[contains(., '{task_name}')])]",
                )
            )
        )

        assert created_task.is_displayed()


@allure.feature("Задачи (UI)")
@allure.title("TC-05: Редактирование названия задачи")
def test_ui_edit_task_title(authorized_driver, created_task):
    driver = authorized_driver
    wait = WebDriverWait(driver, 10)
    driver.refresh()

    old_title = created_task["title"]
    new_title = f"Updated_{uuid.uuid4().hex[:6]}"

    with allure.step(
        "Навести на задачу, нажать карандаш и ввести новое название"
    ):
        # Находим карточку задачи по её заголовку
        task_title_el = wait.until(
            EC.visibility_of_element_located(
                (
                    By.XPATH,
                    "//*[@data-testid='board-task-title' "
                    f"and contains(., '{old_title}')]",
                )
            )
        )

        # Наводим курсор на карточку,
        # чтобы появилась иконка карандаша
        ActionChains(driver).move_to_element(task_title_el).perform()

        # Кликаем по появившейся иконке редактирования внутри блока заголовка
        edit_icon = wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//*[@data-testid='board-task-title' "
                    f"and contains(., '{old_title}')]"
                    "//*[name()='svg' or @role='button']",
                )
            )
        )

        edit_icon.click()

        # Находим открывшийся <textarea> внутри board-task-title и меняем текст
        edit_textarea = wait.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "[data-testid='board-task-title'] textarea")
            )
        )
        edit_textarea.send_keys(Keys.CONTROL + "a")
        edit_textarea.send_keys(new_title)
        edit_textarea.send_keys(Keys.ENTER)

        with allure.step("Проверить, что название задачи обновилось на доске"):
            updated_el = wait.until(
                EC.visibility_of_element_located(
                    (
                        By.XPATH,
                        "//*[@data-testid='board-task-title' "
                        f"and contains(., '{new_title}')]",
                    )
                )
            )
            assert updated_el.is_displayed()


@allure.feature("Задачи (UI)")
@allure.title("TC-07: Удаление задачи через контекстное меню")
def test_ui_delete_task_via_context_menu(authorized_driver, created_task):
    driver = authorized_driver
    wait = WebDriverWait(driver, 10)
    driver.refresh()
    task_title = created_task["title"]

    with allure.step("Открыть контекстное меню задачи и подтвердить удаление"):
        menu_btn = wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//*[@data-testid='tw-task']"
                    "[.//*[@data-testid='board-task-title' "
                    f"and contains(., '{task_title}')]]"
                    "//*[@data-testid='board-task-menu']",
                )
            )
        )
        menu_btn.click()

        # Кликаем 'Удалить' в выпадающем меню по data-testid
        wait.until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "[data-testid='menu-item-delete']")
            )
        ).click()

        # Подтверждаем удаление в модальном окне
        wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//*[@role='button' or self::button]"
                    "[contains(., 'Удалить')]",
                )
            )
        ).click()

    with allure.step(
        "Обновить страницу (F5) и убедиться, что задача удалена на сервере"
    ):
        driver.refresh()
        assert (
            len(
                driver.find_elements(
                    By.XPATH,
                    "//*[@data-testid='board-task-title' "
                    f"and contains(., '{task_title}')]",
                )
            )
            == 0
        )


@allure.feature("Задачи (UI)")
@allure.title("TC-08: Проверка изоляции чатов между разными задачами")
def test_ui_task_chats_isolation(authorized_driver, api_headers):
    driver = authorized_driver
    wait = WebDriverWait(driver, 10)

    t1_title = f"Тест_1_{uuid.uuid4().hex[:5]}"
    t2_title = f"Тест_2_{uuid.uuid4().hex[:5]}"
    t1_id = requests.post(
        f"{BASE_URL}/tasks",
        json={"title": t1_title, "columnId": COLUMN_ID},
        headers=api_headers,
    ).json()["id"]
    t2_id = requests.post(
        f"{BASE_URL}/tasks",
        json={"title": t2_title, "columnId": COLUMN_ID},
        headers=api_headers,
    ).json()["id"]
    driver.refresh()

    secret_msg = f"Msg_{uuid.uuid4().hex[:8]}"
    chat_input_locator = (
        By.XPATH,
        "//div[@role='textbox' and @contenteditable='true']"
        "[.//p[@data-placeholder='Напишите сообщение в чат']]",
    )

    try:
        with allure.step("Открыть чат задачи 'Тест_2' и отправить сообщение"):
            wait.until(
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//*[@data-testid='board-task-title' "
                        f"and contains(., '{t2_title}')]",
                    )
                )
            ).click()

            chat_input = wait.until(
                EC.element_to_be_clickable(chat_input_locator)
            )
            chat_input.click()
            chat_input.send_keys(secret_msg + Keys.ENTER)

            assert wait.until(
                EC.visibility_of_element_located(
                    (By.XPATH, f"//*[contains(text(), '{secret_msg}')]")
                )
            ).is_displayed()

            with allure.step(
                "Открыть чат задачи 'Тест_1' "
                "и проверить отсутствие сообщения из 'Тест_2'"
            ):
                wait.until(
                    EC.element_to_be_clickable(
                        (
                            By.XPATH,
                            "//*[@data-testid='board-task-title' "
                            f"and contains(., '{t1_title}')]",
                        )
                    )
                ).click()

            wait.until(EC.visibility_of_element_located(chat_input_locator))
            visible_msgs = [
                el
                for el in driver.find_elements(
                    By.XPATH, f"//*[contains(text(), '{secret_msg}')]"
                )
                if el.is_displayed()
            ]
            assert len(visible_msgs) == 0

    finally:
        requests.put(
            f"{BASE_URL}/tasks/{t1_id}",
            json={"deleted": True},
            headers=api_headers,
        )
        requests.put(
            f"{BASE_URL}/tasks/{t2_id}",
            json={"deleted": True},
            headers=api_headers,
        )


@allure.feature("Чаты (UI)")
@allure.title("TC-12: Добавление участников в чат")
def test_ui_add_user_to_group_chat(authorized_driver, created_group_chat):
    driver = authorized_driver
    wait = WebDriverWait(driver, 10)
    driver.refresh()

    chat_name = created_group_chat["title"]
    user2_row_id = "0a5356f7-2113-4ed6-bdf7-45afebddfce7"

    with allure.step(
        "Открыть созданный чат в левой панели и перейти в редактирование"
    ):
        chat_xpath = (
            "//*[@data-testid='group-chat-item' "
            f"and contains(., '{chat_name}')]"
        )
        if not driver.find_elements(By.XPATH, chat_xpath):
            wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//*[text()='Личные чаты']")
                )
            ).click()

        chat_item = wait.until(
            EC.element_to_be_clickable((By.XPATH, chat_xpath))
        )
        chat_item.click()

        wait.until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "[data-testid='edit-group-chat']")
            )
        ).click()

    with allure.step("Выбрать пользователя user2@yandex.com и сохранить"):
        # Находим чекбокс в строке user2 по его точному data-row-id
        checkbox = wait.until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    f"[data-testid='employee-sticker-field-list']"
                    f"[data-row-id='{user2_row_id}'] [role='checkbox']",
                )
            )
        )
        checkbox.click()

        wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//*[@role='button' or self::button]"
                    "[contains(., 'Сохранить')]",
                )
            )
        ).click()

    with allure.step(
        "Проверить, что пользователь добавлен в список участников чата"
    ):
        wait.until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "[data-testid='edit-group-chat']")
            )
        ).click()
        checked_box = wait.until(
            EC.visibility_of_element_located(
                (
                    By.CSS_SELECTOR,
                    f"[data-testid='employee-sticker-field-list']"
                    f"[data-row-id='{user2_row_id}'] "
                    "[role='checkbox'][aria-checked='true']",
                )
            )
        )

        assert checked_box.is_displayed()
