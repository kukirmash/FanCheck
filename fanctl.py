#!/usr/bin/python -I
"""Чтение hwmon и временное управление через каналы stdin/stdout."""
import fcntl
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

ROOT = Path('/sys/class/hwmon')
HELPER = '/usr/lib/fancheck/fanctl.py'
LIMIT = 85
MAX_OFF = 180


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def number(path):
    try:
        return int(read(path))
    except ValueError:
        return None


def temperature():
    values = []
    for chip in ROOT.glob('hwmon*'):
        if read(chip/'name') in ('k10temp', 'coretemp', 'zenpower', 'cpu_thermal'):
            for path in chip.glob('temp*_input'):
                value = number(path)
                if value is not None and value > 0:
                    values.append(value / 1000)
    return max(values, default=None)


def channels():
    result = {}
    for chip in sorted(ROOT.glob('hwmon*')):
        name = read(chip/'name')
        if not name.startswith('nct67'):
            continue
        for path in sorted(chip.glob('pwm[0-9]*')):
            idx = path.name[3:]
            if idx.isdecimal() and (chip/f'pwm{idx}_enable').exists():
                result[f'{name}:{idx}'] = path.resolve()
    return result


class Controller:
    def __init__(self):
        self.saved = {}
        self.deadlines = {}
        self.events = []

    def restore(self, key):
        if key not in self.saved:
            return
        path, mode, pwm = self.saved[key]
        if mode == 1:
            path.write_text(str(pwm))
        path.with_name(path.name+'_enable').write_text(str(mode))
        del self.saved[key]
        self.deadlines.pop(key, None)

    def restore_all(self):
        errors = []
        for key in list(self.saved):
            try:
                self.restore(key)
            except OSError as exc:
                errors.append(str(exc))
        if errors:
            raise OSError('; '.join(errors))

    def check(self):
        if not self.saved:
            return
        temp = temperature()
        if temp is None or temp >= LIMIT:
            self.restore_all()
            self.events.append('Исходные режимы восстановлены: температура высокая или недоступна')
        for key, end in list(self.deadlines.items()):
            if end <= time.monotonic():
                self.restore(key)
                self.events.append(f'{key}: время проверки истекло')

    def command(self, op, args):
        if op == 'state':
            return
        if op == 'restore':
            return self.restore_all()
        if op == 'driver' and not channels():
            subprocess.run(['/usr/bin/modprobe', 'nct6775'], check=True, timeout=8)
            return
        if op != 'set':
            raise ValueError('Неизвестная команда')
        key, mode = args['key'], args['mode']
        if mode == 'auto':
            return self.restore(key)
        value = {'off': 0, 'pct': 128, 'max': 255}[mode]
        seconds = int(args.get('seconds', MAX_OFF))
        temp = temperature()
        if not 1 <= seconds <= MAX_OFF or temp is None or temp >= LIMIT:
            raise ValueError('Проверьте температуру CPU и длительность теста')
        path = channels()[key]
        enable = path.with_name(path.name+'_enable')
        old, pwm = number(enable), number(path)
        if old is None or pwm is None or old == 1 and pwm == 0 and key not in self.saved:
            raise ValueError('Нельзя безопасно восстановить режим канала')
        self.saved.setdefault(key, (path, old, pwm))
        try:
            enable.write_text('1')
            path.write_text(str(value))
        except OSError:
            self.restore(key)
            raise
        if mode == 'off':
            self.deadlines[key] = time.monotonic() + seconds
        else:
            self.deadlines.pop(key, None)


def serve():
    ctl = Controller()
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    last = time.monotonic()
    buf = b''
    try:
        while not stopping and time.monotonic() - last < 10:
            ctl.check()
            if not select.select([0], [], [], 0.5)[0]:
                continue
            data = os.read(0, 2048)
            if not data or len(buf) + len(data) > 2048:
                break
            buf += data
            if b'\n' not in buf:
                continue
            line, buf = buf.split(b'\n', 1)
            last = time.monotonic()
            error = None
            try:
                op, args = json.loads(line)
                ctl.command(op, args)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                error = str(exc)
            print(json.dumps([error, ctl.deadlines, ctl.events, list(ctl.saved)]), flush=True)
            ctl.events.clear()
    finally:
        for attempt in range(3):
            try:
                ctl.restore_all()
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(.15)


class Session:
    def __init__(self):
        self.proc = None
        self.log = []
        self.labels = Path.home()/'.local/share/fancheck/labels.json'
        self.names = json.loads(read(self.labels) or read(Path('/var/lib/fancheck/labels.json')) or '{}')
        self.deadlines = {}
        self.changed = []

    def record(self, text):
        self.log.insert(0, dict(t=time.strftime('%H:%M:%S'), text=text))
        del self.log[40:]

    def exchange(self, op, args):
        if self.proc is None:
            if op in ('state', 'restore') or args.get('mode') == 'auto':
                return
            if not Path(HELPER).is_file():
                raise ValueError('Для управления установите пакет Fan Check 3')
            self.proc = subprocess.Popen(['/usr/bin/pkexec', '--disable-internal-agent', HELPER],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            if self.proc.stdout.readline().strip() != 'ready':
                self.proc = None
                raise ValueError('Управление не разрешено или уже открыто в другом сеансе')
        try:
            self.proc.stdin.write(json.dumps([op, args])+'\n')
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            if not line:
                raise BrokenPipeError('Нет доступа к управлению или сеанс завершён')
            error, self.deadlines, events, self.changed = json.loads(line)
        except (OSError, ValueError):
            self.proc = None
            self.changed = []
            self.deadlines = {}
            raise
        for event in events:
            self.record(event)
        if error:
            raise ValueError(error)

    def run(self, op, args):
        key = args.get('key')
        if op == 'label':
            self.names[key] = args['label']
            self.labels.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.labels.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.names, ensure_ascii=False))
            tmp.replace(self.labels)
            return
        self.exchange(op, args)
        if op == 'set':
            action = {'auto':'Исходный режим','pct':'50 %','max':'Максимум','off':'Стоп'}[args['mode']]
            self.record(f'{self.names.get(key) or key}: {action}')
        elif op == 'restore':
            self.record('Восстановлены исходные режимы')

    def state(self):
        self.exchange('state', {})
        fans = []
        for key, path in channels().items():
            idx = int(key.split(':')[1])
            pwm = number(path)
            left = self.deadlines.get(key)
            fans.append(dict(key=key, idx=idx, label=self.names.get(key) or f'Канал {idx}',
                             rpm=number(path.parent/f'fan{idx}_input'), writable=pwm is not None,
                             pwm_pct=None if pwm is None else round(pwm*100/255), off=pwm==0,
                             off_left=None if left is None else max(0, round(left-time.monotonic()))))
        return dict(fans=fans, temp=temperature(), temp_limit=LIMIT, max_off=MAX_OFF,
                    any_off=any(f['off'] for f in fans), log=self.log, changed=bool(self.changed))


if __name__ == '__main__':
    if os.geteuid() != 0:
        sys.exit('Требуется Polkit')
    with open('/run/fancheck.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print('ready', flush=True)
        serve()
