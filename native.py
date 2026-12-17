#!/usr/bin/python
"""Fan Check · Linux hwmon."""
from fanctl import Session
from pathlib import Path
from threading import Thread

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

ICON = Path(__file__).resolve().with_name('fan-check.svg')
if not ICON.exists():
    ICON = Path('/usr/share/fancheck/fan-check.svg')
CSS = '''
.surface {background:#1c1c1c;color:#f1ece6;font-family:monospace;}
.top {padding:9px 14px;}
.brand {font-size:19px;font-weight:800;letter-spacing:-.7px;}
.small {color:#bcb6b0;font-size:13px;}
.panel {background:#252525;border:1px solid #494949;border-radius:15px;padding:10px 14px;}
.channel {padding:8px 11px;}
.channel:hover {background:#2b2b2b;border-color:#62605f;}
.value {font-weight:700;font-size:17px;}
.muted {color:#a49f99;}
.hot {color:#ff8878;}
.surface button.round {background:#333;border-radius:100px;min-width:28px;min-height:28px;padding:2px;}
.surface button.round:hover,.surface menubutton > button:hover {background:#474747;}
.surface progressbar trough,.surface progressbar progress {min-height:5px;border:none;border-radius:6px;}
.surface progressbar trough {background:#484644;}
.surface progressbar progress {background:#ff8676;}
.bottom {border-top:1px solid #393939;padding:13px 15px;}
button.restore {background:#f1ebe5;color:#1c1c1c;border-radius:30px;font-weight:800;font-size:17px;min-height:48px;padding:0;}
button.restore:hover {background:white;}
button.restore:active {background:#dfd7ce;}
'''


def label(text='', style='small', **props):
    return Gtk.Label(label=text, xalign=0, css_classes=[style], **props)


def column(gap=6, **props):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap, **props)


def menu(items, icon, tip):
    box = column(2)
    pop = Gtk.Popover(child=box)
    def select(_, callback):
        pop.popdown()
        callback()
    for title, action in items:
        if not title:
            box.append(Gtk.Separator())
            continue
        button = Gtk.Button(child=label(title, 'hot' if title.startswith('Стоп') else 'option'),
                            css_classes=['flat'])
        button.connect('clicked', select, action)
        box.append(button)
    return Gtk.MenuButton(icon_name=icon, popover=pop, tooltip_text=tip,
                          css_classes=['flat'], valign=Gtk.Align.CENTER)


class Channel(Gtk.Box):
    def __init__(self, app, fan):
        super().__init__(spacing=10, css_classes=['panel', 'channel'])
        self.app = app
        self.key = fan['key']
        self.number = label(f"{fan['idx']:02}")
        self.name = label('', 'value', hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.speed = label('', 'value', halign=Gtk.Align.END)
        self.bar = Gtk.ProgressBar(width_request=110, valign=Gtk.Align.CENTER)
        self.percent = label('', width_chars=4)
        self.percent.set_xalign(1)
        self.actions = menu([
            ('Исходный режим', lambda: self.change('auto')),
            ('50 %', lambda: self.change('pct', value=50)),
            ('Максимум', lambda: self.change('max')),
            (None, None), ('Стоп на 20 с', lambda: self.stop(20)),
            ('Стоп до лимита', lambda: self.stop(None)),
            (None, None), ('Переименовать', self.rename)
        ], 'view-more-symbolic', 'Управление каналом')
        for item in (self.number, self.name, self.speed, self.bar, self.percent, self.actions):
            self.append(item)
        self.update(fan)

    def update(self, f):
        self.fan = f
        self.name.set_text(f['label'])
        self.name.set_tooltip_text(f"{f['label']} · {self.key}")
        rpm, pwm, left = f['rpm'], f['pwm_pct'], f['off_left']
        text = f'{rpm} RPM' if rpm is not None else 'Нет RPM'
        if f['off']:
            text = 'Стоп' if left is None else f'Стоп {left} с'
        self.speed.set_text(text)
        self.speed.set_css_classes(['value', 'hot' if f['off'] else 'running' if rpm else 'muted'])
        self.bar.set_fraction(max(0, min(1, (pwm or 0) / 100)))
        self.percent.set_text(f'{pwm}%' if pwm is not None else 'н/д')
        self.percent.set_tooltip_text('Сигнал ШИМ')

    def change(self, mode, **kwargs):
        if not self.fan['writable']:
            return self.app.notify('Канал доступен только для чтения')
        self.app.send('set', dict(key=self.key, mode=mode, **kwargs))

    def stop(self, seconds):
        s = self.app.state
        duration = min(seconds or s['max_off'], s['max_off'])
        body = (f"Канал {self.key} · до {duration} с. Порог защиты: {s['temp_limit']:g} °C. "
                'Не останавливайте помпу или охлаждение процессора. Следите за температурой.')
        self.app.confirm(f"Остановить «{self.fan['label']}»?", body, 'Остановить',
                         lambda: self.change('off', seconds=duration))

    def rename(self):
        entry = Gtk.Entry(text=self.fan['label'], max_length=60, activates_default=True)
        self.app.confirm('Название канала', self.key, 'Сохранить', lambda: self.app.send(
            'label', {'key': self.key, 'label': entry.get_text().strip()}), entry)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id='ru.multitool.fancheck.Native')
        self.rows = {}
        self.session = Session()
        self.state = None
        self.busy = False
        self.pending = None

    def do_activate(self):
        if self.get_active_window():
            self.win.present()
            return
        self.get_style_manager().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, 600)
        self.win = Adw.ApplicationWindow(application=self, title='Fan Check', default_width=820,
                                         default_height=680, width_request=320, height_request=320)
        root = column(0, css_classes=['surface'])
        self.overlay = Adw.ToastOverlay(child=root)
        self.win.set_content(self.overlay)
        top = Gtk.Box(spacing=10, css_classes=['top'])
        top.append(Gtk.Image(file=str(ICON), pixel_size=27))
        top.append(label('Fan Check', 'brand', hexpand=True))
        top.append(menu([('Обновить', self.poll), ('Журнал', self.history),
                         ('О программе', self.about)], 'open-menu-symbolic', 'Меню'))
        close = Gtk.Button(icon_name='window-close-symbolic', css_classes=['round'], tooltip_text='Закрыть')
        close.connect('clicked', lambda *_: self.win.close())
        top.append(close)
        root.append(Gtk.WindowHandle(child=top))
        content = column(10, margin_start=15, margin_end=15, margin_bottom=12, margin_top=5)
        clamp = Adw.Clamp(child=content, maximum_size=1060, tightening_threshold=860)
        root.append(Gtk.ScrolledWindow(child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        stats = Gtk.Box(spacing=10, homogeneous=True)
        self.temp, self.count = label('', 'brand'), label('', 'brand')
        for title, item in [('Температура CPU', self.temp), ('Вращаются', self.count)]:
            card = column(3, css_classes=['panel'])
            card.append(label(title))
            card.append(item)
            stats.append(card)
        content.append(stats)
        self.status = label('Чтение датчиков…', wrap=True)
        content.append(self.status)
        self.start = Gtk.Button(label='Загрузить драйвер nct6775', visible=False)
        self.start.connect('clicked', lambda *_: self.send('driver', {}))
        content.append(self.start)
        self.listing = column(7)
        content.append(self.listing)
        footer = column(0, css_classes=['bottom'])
        self.restore = Gtk.Button(label='Вернуть настройки', css_classes=['restore'], sensitive=False)
        self.restore.connect('clicked', lambda *_: self.send('restore', {}))
        footer.append(Adw.Clamp(child=self.restore, maximum_size=1030, tightening_threshold=830))
        root.append(footer)
        self.compact = Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 580px'))
        self.win.add_breakpoint(self.compact)
        for event in ('apply', 'unapply'):
            self.compact.connect(event, lambda _, narrow=event=='apply': self.resize(narrow))
        self.narrow = False
        self.win.present()
        self.poll()
        GLib.timeout_add(1500, self.poll)

    def resize(self, narrow):
        self.narrow = narrow
        for row in self.rows.values():
            row.number.set_visible(not narrow)
            row.bar.set_visible(not narrow)
            row.set_spacing(5 if narrow else 12)

    def notify(self, message):
        self.overlay.add_toast(Adw.Toast(title=GLib.markup_escape_text(message)))

    def confirm(self, title, body, action, callback, entry=None):
        dialog = Adw.AlertDialog(heading=title, body=body)
        dialog.add_response('cancel', 'Отмена')
        dialog.add_response('ok', action)
        dialog.set_close_response('cancel')
        dialog.set_default_response('ok' if entry else 'cancel')
        dialog.set_response_appearance('ok', Adw.ResponseAppearance.SUGGESTED if entry else Adw.ResponseAppearance.DESTRUCTIVE)
        if entry:
            dialog.set_extra_child(entry)
        dialog.connect('response', lambda _, response: callback() if response == 'ok' else None)
        dialog.present(self.win)

    def history(self):
        lines = [f"{v['t']}   {v['text']}" for v in (self.state or {}).get('log', [])]
        dialog = Adw.AlertDialog(heading='Журнал', body='\n'.join(lines) or 'Событий пока нет')
        dialog.add_response('close', 'Закрыть')
        dialog.present(self.win)

    def about(self):
        Adw.AboutDialog(application_name='Fan Check', version='3.0.0',
                        comments='Диагностика вентиляторов · GTK 4 и Linux hwmon').present(self.win)

    def send(self, path, body):
        if not self.state or self.pending:
            return self.notify('Дождитесь обновления данных')
        self.pending = (path, body)
        self.listing.set_sensitive(False)
        self.restore.set_sensitive(False)
        self.poll()

    def poll(self):
        if not self.busy:
            self.busy = True
            Thread(target=self.fetch, args=(self.pending,), daemon=True).start()
        return True

    def fetch(self, command):
        error = None
        if command:
            try:
                self.session.run(*command)
            except (OSError, ValueError) as exc:
                error = str(exc)
        try:
            state = self.session.state()
        except (OSError, ValueError) as exc:
            error = str(exc)
            state = None
        GLib.idle_add(self.render, state, command, error)

    def render(self, s, command=None, error=None):
        self.busy = False
        if command or not s:
            self.pending = None
        if error:
            self.notify(error)
        self.state = s
        self.start.set_visible(bool(s and not s['fans']))
        self.start.set_sensitive(not self.pending)
        self.listing.set_visible(bool(s))
        self.listing.set_sensitive(not self.pending)
        self.restore.set_sensitive(bool(s and not self.pending and s['changed']))
        if not s:
            self.status.set_text('Не удалось прочитать датчики. Повторяю…')
            self.temp.set_text('н/д')
            self.count.set_text('н/д')
            return
        if self.pending:
            self.poll()
        fans, temp = s['fans'], s['temp']
        self.temp.set_text('н/д' if temp is None else f'{temp:g} °C')
        hot = temp is not None and temp >= s['temp_limit'] - 12
        self.temp.set_css_classes(['brand', 'hot' if hot else 'normal'])
        self.count.set_text(f"{sum((f['rpm'] or 0) > 0 for f in fans)} из {len(fans)}")
        info = 'Каналы · обороты и ШИМ' if fans else 'Каналы не найдены'
        if s['any_off']:
            info += '\nЕсть остановленные каналы. Проверьте охлаждение.'
        if hot:
            info += '\nВысокая температура CPU'
        self.status.set_text(info)
        self.status.set_css_classes(['small', 'hot' if hot or s['any_off'] else 'normal'])
        if list(self.rows) != [f['key'] for f in fans]:
            for row in self.rows.values():
                self.listing.remove(row)
            self.rows = {f['key']: Channel(self, f) for f in fans}
            for row in self.rows.values():
                self.listing.append(row)
            self.resize(self.narrow)
        else:
            for f in fans:
                self.rows[f['key']].update(f)


if __name__ == '__main__':
    GLib.set_application_name('Fan Check')
    raise SystemExit(App().run())
