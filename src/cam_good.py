import sensor, time
from pyb import UART, LED

# === ШАГ 1. ИНИЦИАЛИЗАЦИЯ КАМЕРЫ И ПАРАМЕТРОВ ===
sensor.reset()
sensor.set_pixformat(sensor.RGB565)
sensor.set_framesize(sensor.QVGA) # 320x240 пикселей
sensor.skip_frames(10)

sensor.set_auto_gain(False)
sensor.set_auto_whitebal(False)
sensor.set_auto_exposure(False, exposure_us=5000)

# LAB порог фиолетового маяка: (L_min, L_max, A_min, A_max, B_min, B_max)
THRESHOLD = (20, 80, 20, 80, -80, -20)

uart = UART(3)
uart.init(9600, bits=8, parity=None, stop=1, timeout_char=1000)
clock = time.clock()

# Светодиод камеры: 1 красный, 2 зеленый, 3 синий
led_r = LED(1)
led_g = LED(2)
led_b = LED(3)

def set_led(r, g, b):
    led_r.on() if r else led_r.off()
    led_g.on() if g else led_g.off()
    led_b.on() if b else led_b.off()

set_led(0, 0, 0)

# Геометрический центр кадра (QVGA: 320x240)
CENTER_X = 160
CENTER_Y = 120

BOX_W = 36
BOX_H = 36
LEFT = CENTER_X - BOX_W // 2
RIGHT = CENTER_X + BOX_W // 2
TOP = CENTER_Y - BOX_H // 2
BOT = CENTER_Y + BOX_H // 2

# Временные и пороговые настройки
START_DELAY_MS = 20000    # Тестовая пауза (3 сек)
FOLLOWER_FLY_MS = 4000   # Пауза на перелет и выравнивание верхнего дрона (4 сек)
CHECK_INTERVAL_MS = 400  # Интервал между замерами для проверки остановки (0.4 сек)
STOP_TOL_PX = 5          # Допустимое дрожание (в пикселях), когда нижний дрон стоит
STABLE_CHECKS = 3        # Сколько замеров подряд дрон должен стоять (3 * 0.4 = 1.2 сек)

# Состояния алгоритма
STATE_CHECK_CENTER = 2   # Шаг 2: проверка попадания в центр и доводка
STATE_WAIT_MOVE    = 3   # Шаг 3: ожидание выхода маяка из области центра
STATE_WAIT_STOP    = 4   # Шаг 4: ожидание остановки нижнего дрона


def is_in_center(cx, cy):
    """Проверяет, находится ли центр маяка внутри Области центра."""
    return (LEFT <= cx <= RIGHT) and (TOP <= cy <= BOT)


def run_centering(cx, cy):
    """Подпрограмма «Центрирование»: расчет смещения, отправка по UART и пауза."""
    err_x = cx - CENTER_X
    err_y = cy - CENTER_Y

    uart.write("MOVE,{},{}\n".format(err_x, err_y))
    print("Центрирование -> отправлено: MOVE,{},{}".format(err_x, err_y))
    set_led(0, 1, 0)  # отправила: зеленый

    # Ждем, пока верхний дрон перелетит и выровняет горизонт
    wait_start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), wait_start) < FOLLOWER_FLY_MS:
        clock.tick()
        img = sensor.snapshot()
        img.draw_rectangle(LEFT, TOP, BOX_W, BOX_H, color=(0, 255, 255))


# --- Стартовая пауза на взлет ---
print("Ожидание взлета дронов...")
start_time = time.ticks_ms()
while time.ticks_diff(time.ticks_ms(), start_time) < START_DELAY_MS:
    clock.tick()
    img = sensor.snapshot()
    img.draw_rectangle(LEFT, TOP, BOX_W, BOX_H, color=(255, 255, 0))

print("Старт алгоритма: Шаг 2 (проверка центра)")
state = STATE_CHECK_CENTER

# Переменные для Шага 4 (проверка неподвижности)
x_prev, y_prev = 0, 0
last_check_time = 0
stable_count = 0

# === ОСНОВНОЙ РАБОЧИЙ ЦИКЛ ===
while True:
    clock.tick()
    img = sensor.snapshot()
    now = time.ticks_ms()

    # Рисуем Область центра для визуального контроля в IDE
    img.draw_rectangle(LEFT, TOP, BOX_W, BOX_H, color=(0, 255, 0))

    # Ищем светящийся прямоугольник нижнего дрона (объединяем 2 диода в 1 пятно)
    blobs = img.find_blobs([THRESHOLD], pixels_threshold=10, area_threshold=10, merge=True, margin=20)
    if not blobs:
        set_led(0, 0, 0)  # ничего не найдено: выключен
        continue

    b = max(blobs, key=lambda x: x.pixels())
    cx, cy = b.cx(), b.cy()
    set_led(1, 0, 1)  # обнаружено: фиолетовый

    # Отрисовка найденного маяка
    img.draw_rectangle(b.rect(), color=(255, 0, 0))
    img.draw_cross(cx, cy, color=(255, 0, 0))

    # --- ШАГ 2: Проверка положения и доводка ---
    if state == STATE_CHECK_CENTER:
        if is_in_center(cx, cy):
            print("Маяк в области центра -> переходим к Шагу 3 (удержание)")
            state = STATE_WAIT_MOVE
        else:
            print("Маяк не в центре -> запуск доводки")
            run_centering(cx, cy)
            # После возврата остаемся в STATE_CHECK_CENTER для повторной проверки

    # --- ШАГ 3: Ожидание начала смещения ---
    elif state == STATE_WAIT_MOVE:
        if not is_in_center(cx, cy):
            print("Начало смещения! Переходим к Шагу 4 (ждем остановки)")
            x_prev, y_prev = cx, cy
            last_check_time = now
            stable_count = 0
            state = STATE_WAIT_STOP

    # --- ШАГ 4: Ожидание остановки нижнего дрона ("Конец смещения") ---
    elif state == STATE_WAIT_STOP:
        if time.ticks_diff(now, last_check_time) >= CHECK_INTERVAL_MS:
            step_dx = abs(cx - x_prev)
            step_dy = abs(cy - y_prev)

            if step_dx < STOP_TOL_PX and step_dy < STOP_TOL_PX:
                stable_count += 1
            else:
                stable_count = 0

            x_prev, y_prev = cx, cy
            last_check_time = now

            if stable_count >= STABLE_CHECKS:
                print("Конец смещения! Нижний дрон остановился -> запускаем центрирование")
                run_centering(cx, cy)
                # Возвращаемся на Шаг 2 для контрольной проверки и доводки
                state = STATE_CHECK_CENTER
