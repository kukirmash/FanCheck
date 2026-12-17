<h1 align="center">
  <img src="fan-check.svg" width="80" height="80" alt=""><br>
  FanCheck
</h1>

<p align="center"><a href="#english">English</a> · <a href="#русский">Русский</a></p>

<p align="center">
  <img src="fancheck-ui.png" width="820" alt="FanCheck: CPU temperature, RPM and PWM for seven fan channels"><br>
  <em>Sample readings · Демонстрационные показания</em>
</p>

## English

FanCheck helps you identify a noisy case fan on Linux. Watch RPM, PWM duty cycle and CPU temperature while you change one channel at a time. The native GTK 4 and Libadwaita interface is in Russian.

FanCheck reads Linux `hwmon` directly. There is no web server, listening port or persistent service. Monitoring and renaming channels require no administrator privileges. Polkit starts a temporary helper when you change fan settings or load the driver.

### Install on CachyOS or Arch Linux

Run `makepkg` as a regular user. Fan control requires a running Polkit authentication agent in your desktop session.

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/kukirmash/FanCheck.git
cd FanCheck
makepkg -si
fancheck-gui
```

You can also launch **Fan Check** from the application menu. The package installs the privileged helper in `/usr/lib/fancheck/`. Running the source alone does not install it.

### Check a fan

1. Identify a case fan header on your motherboard. Use the channel menu to give it a name.
2. Select **50 %** or **Максимум** (maximum) and listen for a change in noise. PWM percentage is a control signal, not a measured speed.
3. Select **Исходный режим** to restore that channel or **Вернуть настройки** to restore all channels changed in this session.

**Never stop a CPU cooler, pump or unidentified fan.** The stop options request zero PWM for 20 or 180 seconds. Some controllers keep the fan spinning. Check the RPM reading and verify airflow yourself.

### Hardware and limits

Sensor readings were tested on CachyOS with an NCT6798 controller. FanCheck looks for `nct67*` devices with PWM controls. If no channels appear, the app offers to load the `nct6775` kernel module. Actual support depends on the board and firmware.

The helper attempts to restore the previous settings when the window closes, communication is lost, or the CPU temperature reaches 85 °C or becomes unavailable. These checks do not protect against a system crash or a forcibly killed helper. Do not run another fan controller at the same time.

---

## Русский

FanCheck помогает найти шумный корпусный вентилятор в Linux. Меняйте скорость по одному каналу и следите за оборотами, уровнем ШИМ и температурой процессора. Интерфейс на GTK 4 и Libadwaita полностью на русском языке.

Программа читает датчики напрямую через Linux `hwmon`. Веб-сервера, открытого порта и постоянной службы нет. Просмотр показаний и переименование каналов не требуют прав администратора. Для изменения оборотов или загрузки драйвера Polkit запускает временный вспомогательный процесс.

### Установка на CachyOS и Arch Linux

Запускайте `makepkg` от обычного пользователя. Для управления вентиляторами в графическом сеансе должен работать агент аутентификации Polkit.

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/kukirmash/FanCheck.git
cd FanCheck
makepkg -si
fancheck-gui
```

Открыть **Fan Check** можно и через меню приложений. Пакет устанавливает модуль управления в `/usr/lib/fancheck/`. Запуск из исходников сам по себе этот модуль не устанавливает.

### Проверка вентилятора

1. Уточните, к какому разъёму на плате подключён корпусный вентилятор. Назовите канал через его меню.
2. Выберите **50 %** или **Максимум** и прислушайтесь, изменился ли шум. Процент ШИМ показывает уровень управляющего сигнала, а не фактическую скорость вращения.
3. Выберите **Исходный режим** для одного канала или **Вернуть настройки** для всех каналов, изменённых за сеанс.

**Не останавливайте кулер процессора, помпу или вентилятор неизвестного назначения.** При остановке программа задаёт нулевой ШИМ на 20 или 180 секунд. На некоторых платах вентилятор продолжит вращаться. Проверьте показания оборотов и убедитесь, что охлаждение работает.

### Совместимость и ограничения

Чтение датчиков проверено на CachyOS с контроллером NCT6798. Программа ищет устройства `nct67*` с управлением ШИМ. Если каналы не найдены, она предложит загрузить модуль ядра `nct6775`. Поддержка зависит от платы и прошивки.

Вспомогательный процесс пытается вернуть исходные настройки при закрытии окна, потере связи, нагреве процессора до 85 °C или пропаже показаний температуры. Эта защита не сработает при зависании системы или принудительном завершении самого вспомогательного процесса. Не запускайте одновременно другие программы управления вентиляторами.
