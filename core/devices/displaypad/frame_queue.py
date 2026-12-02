"""The DisplayPad's upload queue: only the newest still picture per key waits.

The plugin worker (service.py) takes one item at a time and puts it back while
a fullscreen GIF or an upload holds the pad. Live keys (clock, PC info, timers)
and plugins queue a picture for their key every second or faster, so with a
plain queue.Queue the line grew for as long as the GIF ran.

An item is (key, bgr, frames, page). A still picture (bgr set, no frames)
replaces a still of the same key and page that is still waiting, in its place
in the line: only the newest one would be shown anyway. GIF frame lists,
wake-ups (bgr None) and anything that is not such a tuple are kept as they
come.
"""
import queue


def _still_key(item):
    """(key, page) of a still picture, else None."""
    if isinstance(item, tuple) and len(item) == 4:
        key, bgr, frames, page = item
        if bgr is not None and not frames:
            return (key, page)
    return None


class FrameQueue(queue.Queue):
    """queue.Queue whose put() replaces a waiting still of the same key and page."""

    def _put(self, item):
        mark = _still_key(item)
        if mark is not None:
            for i, old in enumerate(self.queue):
                if _still_key(old) == mark:
                    self.queue[i] = item
                    # queue.Queue.put counts every put as unfinished; nothing
                    # here uses task_done()/join(), but keep the count true.
                    self.unfinished_tasks -= 1
                    return
        self.queue.append(item)

    def has_still(self, key, page):
        """Is a still picture of this key and page still waiting? (A tick of an
        animated key then draws nothing: the line must not grow.)"""
        with self.mutex:
            return any(_still_key(it) == (key, page) for it in self.queue)
