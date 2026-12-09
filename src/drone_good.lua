local uart = Uart.new(4, 9600, Uart.PARITY_NONE, 1)



local ledNumber = 4

local leds = Ledbar.new(ledNumber)



local H = 1.5        -- высота полета, м

local K = 0.0035     -- метров на пиксель

local tx, ty = 0, 0

local flying = false

local rx = ""

local silent = 0



local function setColor(r, g, b)

    for i = 0, ledNumber - 1 do

        leds:set(i, r, g, b)

    end

end



setColor(1, 0, 0)



function callback(event)

end



uartTimer = Timer.new(0.1, function()

    local n = uart:bytesToRead()

    if n and n > 0 then

        rx = rx .. uart:read(n)

        local x, y = string.match(rx, "MOVE,(%-?%d+),(%-?%d+)\n")

        if x then

            rx = ""

            silent = 0

            setColor(1, 0, 1) -- обнаружено: фиолетовый



            Timer.callLater(1, function()

                setColor(0, 1, 0) -- начало движения: зеленый

            end)



            if flying then

                tx = tx + K * tonumber(x)

                ty = ty - K * tonumber(y)

                ap.goToLocalPoint(tx, ty, H)

            end

        end

        if #rx > 128 then rx = "" end

    end



    silent = silent + 1

    if silent == 50 then

        setColor(1, 0, 0) -- 5 с без данных: красный

    end

end)

uartTimer:start()



Timer.callLater(6, function()

    ap.push(Ev.MCE_PREFLIGHT)

end)



Timer.callLater(12, function()

    ap.push(Ev.MCE_TAKEOFF)

end)



Timer.callLater(19, function()

    ap.goToLocalPoint(0, 0, H)

    flying = true

end)



Timer.callLater(60, function()

    ap.push(Ev.MCE_LANDING)

end)