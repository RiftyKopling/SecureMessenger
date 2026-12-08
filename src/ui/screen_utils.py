from PySide6.QtGui import QGuiApplication, QCursor


def get_available_rect(window):
    """Area layar yang bisa dipakai (di luar taskbar) untuk jendela ini."""
    screen = None

    parent = window.parentWidget()
    if parent is not None:
        screen = parent.screen()

    if screen is None:
        screen = (
            QGuiApplication.screenAt(QCursor.pos())
            or QGuiApplication.primaryScreen()
        )

    return screen.availableGeometry()


def fit_to_screen(window, width_ratio, height_ratio,
                  min_size=(0, 0), max_size=None):
    """
    Atur ukuran jendela relatif terhadap layar pengguna.

    - Ukuran = rasio x lebar/tinggi layar, dibatasi min_size dan max_size.
    - Ukuran tidak pernah melebihi area layar (jadi aman di layar kecil
      maupun rasio layar berbeda: 16:9, 16:10, 3:2, dll).
    - Jendela tanpa parent diletakkan di tengah layar.
    """
    rect = get_available_rect(window)

    # Sisakan ruang untuk title bar dan tepi jendela
    max_w = rect.width()
    max_h = rect.height() - 40

    width = int(rect.width() * width_ratio)
    height = int(rect.height() * height_ratio)

    if max_size:
        width = min(width, max_size[0])
        height = min(height, max_size[1])

    width = max(width, min_size[0])
    height = max(height, min_size[1])

    # Batas atas layar selalu menang atas ukuran minimum
    width = min(width, max_w)
    height = min(height, max_h)

    window.setMinimumSize(
        min(min_size[0], max_w),
        min(min_size[1], max_h),
    )
    window.resize(width, height)

    if window.parentWidget() is None:
        window.move(
            rect.x() + (rect.width() - width) // 2,
            rect.y() + (rect.height() - height - 40) // 2 + 20,
        )
