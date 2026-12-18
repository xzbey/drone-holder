-- Глобальный объект светодиодов (4 встроенных RGB-диода на плате Пионера)
leds = Ledbar.new(4)

local function setPurple()
    for i = 0, 3 do
        leds:set(i, 1, 0, 1) -- Фиолетовый: R=1, G=0, B=1
    end
end

-- Обязательная служебная функция по документации Пионера
function callback(event)
end

-- Включаем цвет сразу при запуске
setPurple()

-- Глобальный таймер удерживает фиолетовый цвет постоянно
ledTimer = Timer.new(0.5, setPurple)
ledTimer:start()