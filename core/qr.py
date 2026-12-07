from io import BytesIO

import qrcode


def qr_png(text, *, box_size=10):
    image = qrcode.make(str(text), box_size=box_size, border=4)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
