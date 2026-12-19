from contextlib import nullcontext
import time

from center_pixel_PID import ANGLE_LIMITS_X, ANGLE_LIMITS_Y, START_ANGLE_X, START_ANGLE_Y

def neck_gesture(pico, axis):
    minimum, maximum = (60, 120)
    start_angles = (START_ANGLE_X, START_ANGLE_Y)
    center = start_angles[axis]
    step = 5
    sweep = (
        *range(center, minimum, -step),
        *range(minimum, maximum, step),
        *range(maximum, center, -step),
        center,
    )
    connection = nullcontext(None) if pico is None else pico
    with connection as pico:
        for angle in sweep:
            angles = list(start_angles)
            angles[axis] = angle
            if pico is not None:
                pico.send_angles(*angles)
            else:
                print(tuple(angles))
            time.sleep(0.05)
