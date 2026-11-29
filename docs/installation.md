**English** | [Deutsch](installation.de.md) · [← Overview](../README.md)

# Installation in 8 steps

Commands marked "PC" belong in PowerShell on Windows, all others in the SSH connection to the Pi. Copy them one by one and wait until the
previous one has finished. `<hostname>` stands for the name of your Pi. The user on the Pi may have any name, `pi` below is
an example. Which models are tested is listed in [models.md](models.md).

> **Status:** The steps have not been run through on a fresh device yet. If something is wrong, please open an issue.

> [!TIP]
> **Quick start:** Raspberry Pi OS is already running and you are connected via SSH? Then one command is enough
> (details in [step 5](#5-set-up-the-program)):
>
> ```bash
> curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash
> ```

**Contents:** [1. What you need](#1-what-you-need) · [2. SD card](#2-prepare-the-sd-card-pc) · [3. First start](#3-first-start) ·
[4. config.txt](#4-interfaces-in-configtxt) · [5. Program](#5-set-up-the-program) · [6. Browser](#6-set-up-in-the-browser) ·
[7. Checks](#7-checks-and-common-problems) · [8. Updates](#8-updates) · [Older version](#moving-from-an-older-version) ·
[Uninstall](#uninstall)

## 1. What you need

- Raspberry Pi Zero W, Zero 2 W, 3 or 4 (Pi 5 untested)
- microSD card with at least 16 GB and a suitable power supply
- PC with [Raspberry Pi Imager](https://www.raspberrypi.com/software/)
- Wi-Fi (the Zero W only supports 2.4 GHz)
- Sensors as needed: DHT22, MH-Z19C, DS18B20 (with a 4.7 kΩ resistor)

## 2. Prepare the SD card (PC)

Show your SSH key:

```powershell
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

If this fails, create a key first (Enter for all questions) and repeat the command:

```powershell
ssh-keygen -t ed25519
```

Copy the line starting with `ssh-ed25519`. Only share the file ending in `.pub`.

In Raspberry Pi Imager choose your model and **Raspberry Pi OS Lite** as system:

| Model | System |
|---|---|
| Zero W, Zero, Pi 1 | Lite **32-bit**, 64-bit does not run there |
| Zero 2 W, Pi 3, Pi 4, Pi 5 | Lite **64-bit** |

Under "Edit settings":

| Setting | Value |
|---|---|
| Hostname | free choice, only once on the network |
| Username | **`pi`** (example) |
| Password | your choice, for `sudo` |
| Wi-Fi and country | your network, your country |
| SSH | public key only, paste the copied line |

Write, eject the card, put it into the Pi.

## 3. First start

Switch the Pi on and wait a few minutes. Then connect (PC):

```powershell
ssh pi@<hostname>.local
```

Confirm the first question with `yes`. If the name does not work, use the IP address from your router.

Update the system. This takes long on small devices:

```bash
sudo apt update
```

```bash
sudo systemd-run --unit=aktualisieren -E DEBIAN_FRONTEND=noninteractive apt-get -y upgrade
```

Wait until this command reports `inactive` (`failed` means an error, see `journalctl -u aktualisieren`):

```bash
systemctl is-active aktualisieren
```

## 4. Interfaces in config.txt

Only for MH-Z19C and DS18B20. The app adds the DHT22 itself later. Only what you need. Open:

```bash
sudo nano /boot/firmware/config.txt
```

Add at the end under `[all]`:

```
[all]
# DS18B20 (1-Wire) on GPIO17 (pin 11), not on a pin of a DHT22
dtoverlay=w1-gpio,gpiopin=17
# MH-Z19C on pins 8 and 10
enable_uart=1
```

For the MH-Z19C also turn off the serial console:

```bash
sudo raspi-config nonint do_serial_cons 1
```

On models with Bluetooth, `dtoverlay=disable-bt` helps against dropouts. It turns Bluetooth off.

Restart and connect again:

```bash
sudo reboot
```

Check what the system knows:

```bash
ls -d /proc/device-tree/dht11@* /sys/bus/iio/devices/iio:device* /sys/bus/w1/devices/28-* /dev/serial0 2>/dev/null
```

## 5. Set up the program

**Option A – read first (recommended):** download, look, then run (with `--uart` for the MH-Z19C). The script fetches the program
itself:

```bash
curl -fsSLO https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh
```

```bash
less install.sh
```

```bash
sudo bash install.sh
```

**Option B – one command** (works without a terminal as well):

```bash
curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash
```

With an MH-Z19C on pins 8/10:

```bash
curl -fsSL https://raw.githubusercontent.com/thr-developer/pi-gpio-dashboard/main/install.sh | sudo bash -s -- --uart
```

**Option C – offline or your own changes:** put a checkout or an unpacked package on the Pi and run `sudo bash install.sh` there.
If program files are next to the script, it uses them, otherwise it clones to `/opt/pi-gpio-dashboard-src`.

> [!NOTE]
> At the end the script prints a summary with the address of the page and the **setup code** for the password (step 6).

The script assumes an existing system whose setup it does not know. It installs the app with all its files **without asking**
and skips what is already in place:

1. **Inventory and plan:** system, missing packages with an apt simulation (`apt-get -s install --no-remove`, also shows upgrades and
   dependencies), service user, paths, systemd unit, sudo rule, data to copy, port, other services.
2. **Installation:** `apt-get update` and missing packages (`apt-get install --no-remove`, present ones are skipped), program and
   Python environment (venv, pip), service user `gpiodash`, data folder with a copy of earlier data (never overwritten), unit, port file,
   sudo rule and helper, `systemctl enable` and start of its own service, check that the page answers.
3. **Summary:** what was done, what was skipped as already present, warnings and notes with commands.

It works the same without a terminal (`curl | sudo bash`). `--dry-run` shows the plan only and also works without `sudo` (some
folders of other users are then not readable).

**Never touched:** other services (`gpioapp` of an older version, `pigpiod`, web servers, databases) are never stopped, started,
disabled or uninstalled. They are listed in the summary with the command to run yourself. Packages are only added, never removed.
Packages the script installed newly are noted in `/var/lib/pi-gpio-dashboard-install/manifest` (only root can write it), so that `uninstall.sh --pakete`
can remove exactly these. `config.txt` and the serial console are changed only with `--uart`, package sources only with
`--disable-broken-sources`, the Pi restarts only with `--reboot`. If one of its target paths already exists and was not created by it,
it stops with a message. Removing an old version is done by hand: [Remove the old version](#remove-the-old-version).

Created by the script: service user `gpiodash` (no login, groups `gpio` and `dialout`), program `/opt/pi-gpio-dashboard`, service
`pi-gpio-dashboard`, data folder `/var/lib/pi-gpio-dashboard`, port file `/etc/default/pi-gpio-dashboard`, sudo rule
`/etc/sudoers.d/092-pi-gpio-dashboard` with the helper `/usr/local/sbin/pi-gpio-dashboard-dht-overlay` ([security.md](security.md)),
log `/var/log/pi-gpio-dashboard-install.log`. The login user, SSH and the network stay unchanged. Running it again means updating; its
own service is restarted. If it does not answer afterwards, the previous version runs again.

**Package sources:** `apt-get update` is evaluated. If the main sources (debian.org, raspbian.org, raspberrypi.com/.org) cannot be
reached, the script stops and shows the last apt output (check network, DNS, time). A single broken third-party source (invalid or
expired signature, missing key, 404) is reported with file and URL; the script continues with a warning. With
`--disable-broken-sources` such a file is renamed to `*.disabled` (a backup, nothing is deleted). The main file
`/etc/apt/sources.list` and files that also hold a main source are never renamed.

| Option | Effect |
|---|---|
| `--dry-run` | Inventory and plan only, change nothing |
| `--uart` | Also: serial port for the MH-Z19C, `enable_uart=1` and serial console off. Restart afterwards |
| `--port N` | Fixed port. Error if it is in use |
| `--repo URL`, `--branch NAME` | Other source or branch when the script fetches the program itself |
| `--user NAME` | Name of the service user, default `gpiodash` |
| `--disable-broken-sources` | Rename broken third-party package sources to `*.disabled` |
| `--reboot` | Restart at the end |
| `--uninstall` | Same as `uninstall.sh`, see [Uninstall](#uninstall) |
| `--version` | Shows the version of the script (file `VERSION`) |

An unknown option ends the script with a message and its version. `--yes` is accepted but has no effect any more. The options
`--purge-old`, `--purge-old-packages` and `--old-dir` no longer exist.

**Port:** 80 if it is free and no other web server exists (apache2, nginx, lighttpd, caddy), otherwise automatically the first free one
from 8000 to 8005. A port saved earlier stays. `--port N` sets it. The port is stored in `/etc/default/pi-gpio-dashboard` and shown in the
address at the end.

**Change the port later:** page **Settings** → **Port of the page**. Only 80 and 8000 to 8005 can be chosen, ports in use are blocked.
With a password only after login, not with an API key. After the confirmation (shows the new address) the helper
`/usr/local/sbin/pi-gpio-dashboard-port` writes the port and restarts only the app's own service. It runs as its own systemd unit
`pi-gpio-dashboard-port` and waits up to 30 seconds for the page to answer on the new port. Otherwise it restores the old port and
restarts again. The page moves to the new address by itself or returns to the old one. Log: `journalctl -t pi-gpio-dashboard-port`.
By hand it works the same: `sudo pi-gpio-dashboard-port 8001`.

## 6. Set up in the browser

Open `http://<hostname>/` or `http://<IP address>/`. Choose type and pin under "Add device". Only suitable, free pins are offered. For a
new DHT22 pin the card shows "Becomes active after the next restart" with a button. An output has a start value (0 or 1), set after every
boot. Wiring: [hardware.md](hardware.md). Settings: [configuration.md](configuration.md).

**Password (optional):** without a password the page is open, a warning band says so. To set one, open **Settings** (link at the
top) and enter the **setup code** that `install.sh` shows in its summary (shown again with `sudo pi-gpio-dashboard-passwort --code`).
Forgot the password? On the Pi:

```bash
sudo pi-gpio-dashboard-passwort --reset
```

This removes the password and shows a new setup code. Home Assistant and MQTT are also set up under Settings:
[home-assistant.md](home-assistant.md).

> **Warning:** Run it only on your own network, no port forwarding in the router. More: [security.md](security.md).

## 7. Checks and common problems

See [operation.md](operation.md) and [troubleshooting.md](troubleshooting.md).

```bash
systemctl is-active pi-gpio-dashboard
```

```bash
curl -s http://127.0.0.1/api/values
```

## 8. Updates

Run the script again, it fetches the new version itself. In your own checkout run `git pull --ff-only` first.

```bash
sudo bash install.sh
```

Your own data (`configuration.json`, `.startwerte`, measurements) stay.

## Moving from an older version

Installations with earlier names of this project are taken over by **copying**; the originals stay untouched:

- device list `configuration.json` and `.startwerte` from the folder of the old service `gpioapp` (its `GPIO_APP_STATE` or working
  folder), from `/var/lib/gpio-app` and from a checkout next to `install.sh`
- measurements `/var/lib/gpio-app/messwerte.db` (copied with SQLite, including the WAL file)
- the port from `/etc/default/gpio-app`, if it is free

Nothing is copied over existing files in `/var/lib/pi-gpio-dashboard`. install.sh never touches the old service. Switch it off yourself first,
otherwise both use the same pins and the new one gets another port:

```bash
sudo systemctl disable --now gpioapp
```

```bash
sudo bash install.sh
```

Measurements from MariaDB (very old version) are transferred by `deploy/migrate_mariadb_to_sqlite.py` with
`GPIO_APP_DB=/var/lib/pi-gpio-dashboard/messwerte.db`.

## Remove the old version

`install.sh` deletes nothing. Once the new version runs and the data has been checked, the old one can be removed by hand. Read each
command before running it; what is deleted cannot be recovered.

1. Switch off old services (stops them, deletes nothing):

   ```bash
   sudo systemctl disable --now gpioapp pigpiod
   ```

2. Check which packages would go. Only continue if the list holds nothing you still need:

   ```bash
   apt-get -s purge pigpio pigpiod python3-pigpio
   ```

   Apache and MariaDB only if nothing else uses them (`ls /etc/apache2/sites-enabled /var/www`, `sudo mariadb -e 'SHOW DATABASES'`):

   ```bash
   apt-get -s purge apache2 mariadb-server
   ```

3. Remove the packages (same list as checked):

   ```bash
   sudo apt-get purge pigpio pigpiod python3-pigpio
   ```

4. Leftovers of earlier versions, only after looking at them (`ls -la`, `cat`):

   ```bash
   sudo rm /etc/systemd/system/gpioapp.service /etc/default/gpio-app /etc/sudoers.d/092-gpio-app /etc/sudoers.d/091-gpio-update /usr/local/sbin/gpio-app-dht-overlay
   ```

   ```bash
   sudo systemctl daemon-reload
   ```

   The program folder of the older version, `/var/lib/gpio-app`, the MariaDB database `sensors`
   and the old user stay until you are sure the data has been taken over.

## Uninstall

`uninstall.sh` (next to `install.sh`, also `install.sh --uninstall`) removes without asking only what `install.sh` created: service
`pi-gpio-dashboard` (stop, disable, unit), `/opt/pi-gpio-dashboard`, `/opt/pi-gpio-dashboard-src`, `/etc/default/pi-gpio-dashboard`,
sudo rule, helper, install log and the service user `gpiodash` (only if the script created it). Files that were not created by
`install.sh` stay and are reported. Other software is never touched.

```bash
sudo bash uninstall.sh
```

| Option | Effect |
|---|---|
| `--daten` | Also delete the data in `/var/lib/pi-gpio-dashboard` (device list, measurements). Without it they stay |
| `--pakete` | Also remove the packages `install.sh` installed newly (manifest), only if apt would remove nothing else |
| `--config` | Also remove own lines in `config.txt` (DHT22, `--uart`), backup first. Restart afterwards |
| `--dry-run` | Show only, change nothing |
