pkgname=fancheck
pkgver=3.0.0
pkgrel=1
pkgdesc='Диагностика вентиляторов через Linux hwmon и GTK 4'
arch=('any')
license=('MIT')
depends=('python' 'python-gobject' 'gtk4' 'libadwaita>=1.5' 'polkit' 'kmod')
install=fancheck.install
source=(native.py fanctl.py fan-check.desktop fan-check.svg)
sha256sums=('SKIP' 'SKIP' 'SKIP' 'SKIP')
package() {
  install -Dm755 -t "$pkgdir/usr/lib/fancheck" native.py fanctl.py
  install -Dm644 fan-check.svg "$pkgdir/usr/lib/fancheck/fan-check.svg"
  install -Dm644 fan-check.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/fan-check.svg"
  install -Dm644 fan-check.desktop "$pkgdir/usr/share/applications/fan-check.desktop"
  install -d "$pkgdir/usr/bin"
  ln -s ../lib/fancheck/native.py "$pkgdir/usr/bin/fancheck-gui"
}
