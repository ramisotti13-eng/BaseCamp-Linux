"""Exercise the Everest image transfers with a simulated USB device."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import emax_controller as controller
from core.devices.everest_max import protocol


class PictureDevice:
    def __init__(self, payload, stop_after=None, stale_at=None,
                 final_status=None, bad_checksum=False, write_timeout=None,
                 read_timeout=False):
        self.payload = payload
        self.stop_after = stop_after
        self.stale_at = stale_at
        self.final_status = final_status
        self.bad_checksum = bad_checksum
        self.write_timeout = write_timeout
        self.read_timeout = read_timeout
        self.awaiting_status = False
        self.offset = 0
        self.sent_chunks = []
        self.retried = False
        self.last_report = b""

    def write(self, endpoint, packet):
        pass

    def read(self, endpoint, size, timeout):
        return b"\xff\xaa"

    def ctrl_transfer(self, request_type, request, value, interface, data, timeout):
        if request_type == 0x21:
            if self.awaiting_status:
                raise AssertionError("Must read status before sending another block")
            if self.offset == 128 and self.write_timeout is not None:
                accepted = self.write_timeout
                self.write_timeout = None
                self.last_report = data if accepted else b""
                self.awaiting_status = True
                raise controller.usb.core.USBTimeoutError("test write timeout")
            self.last_report = data
            return len(data)

        self.awaiting_status = False
        if not self.last_report:
            if self.offset:
                return b"\xaa\x55\x10\xfb"
            return bytes(64)
        if self.last_report.startswith(protocol.ERASE_POLL):
            return b"\xaa\x55\x80\xfa"
        if self.last_report.startswith(b"\xaa\x55\x10\x80"):
            return b"\xaa\x55\x10\xfa\x00\x00"
        if self.last_report.startswith(b"\xaa\x55"):
            return bytes(64)

        if self.offset == 128 and self.read_timeout:
            self.read_timeout = False
            self.awaiting_status = True
            raise controller.usb.core.USBTimeoutError("test read timeout")

        self.sent_chunks.append(self.last_report)
        if self.stop_after is not None and self.offset >= self.stop_after:
            return b"\xaa\x55\x10\xfb"
        if len(self.sent_chunks) == 2:
            self.retried = True
            return b"\xaa\x55\x10\xfb"

        end = self.offset + protocol.CHUNK
        if self.last_report != self.payload[self.offset:end]:
            raise AssertionError(f"Wrong image block at byte {self.offset}")
        if self.offset == self.stale_at:
            self.stale_at = None
        elif end == len(self.payload) and self.final_status:
            status = self.final_status.pop(0)
            if status == 0xfc:
                self.offset = end
            return bytes([0xaa, 0x55, 0x10, status]) + bytes(6)
        else:
            self.offset = end

        checksum = protocol.image_checksum(self.payload)
        if self.bad_checksum:
            checksum ^= 1
        return (b"\xaa\x55\x10\xfa" + self.offset.to_bytes(3, "little")
                + checksum.to_bytes(2, "little") + b"\xfa")


class ImageTransfers(unittest.TestCase):
    def check_transfer(self, upload, size, stop_after=None, **device_options):
        # Different chunks make it possible to tell a retry from an advance.
        payload = b"".join(bytes([block % 256]) * protocol.CHUNK
                           for block in range(size // protocol.CHUNK))
        device = PictureDevice(payload, stop_after=stop_after, **device_options)
        progress = io.StringIO()
        with patch.object(controller.time, "sleep"), redirect_stdout(progress):
            if stop_after is None:
                upload(device, payload)
                self.assertEqual(device.offset, size)
            else:
                with self.assertRaisesRegex(RuntimeError, "image upload incomplete"):
                    upload(device, payload)
                self.assertEqual(device.offset, stop_after)
        self.assertTrue(device.retried)
        self.assertEqual(device.sent_chunks[1], device.sent_chunks[2])
        self.assertEqual("PROGRESS:100" in progress.getvalue(), stop_after is None)

    def test_numpad_retries_busy_chunk_and_finishes(self):
        self.check_transfer(lambda dev, data: controller._upload_icon_image(dev, 2, data),
                            protocol.ICON_IMG_SIZE)

    def test_dial_retries_busy_chunk_and_finishes(self):
        self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE)

    def test_dial_retries_stale_acknowledgement_past_64_kib(self):
        self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                            stale_at=65536)

    def test_dial_waits_for_explicit_completion_after_final_retry(self):
        self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                            final_status=[0xfe, 0xfb, 0xfc])

    def test_dial_recovers_from_a_timed_out_write_before_or_after_delivery(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                                    write_timeout=accepted)

    def test_dial_polls_again_when_reading_status_times_out(self):
        self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                            read_timeout=True)

    def test_dial_rejects_incorrect_final_checksum(self):
        with self.assertRaisesRegex(RuntimeError, "could not verify the finished image"):
            self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                                bad_checksum=True)

    def test_dial_rejects_an_acknowledgement_that_skips_a_chunk(self):
        report = b"\xaa\x55\x10\xfa" + (128).to_bytes(3, "little") + bytes(3)
        with self.assertRaisesRegex(RuntimeError, "acknowledged byte 128, expected 64"):
            protocol.dial_chunk_committed(report, 0, 64, protocol.MAIN_IMG_SIZE, 0)

    def test_numpad_fails_if_the_device_stops_acknowledging(self):
        self.check_transfer(lambda dev, data: controller._upload_icon_image(dev, 2, data),
                            protocol.ICON_IMG_SIZE, stop_after=2 * protocol.CHUNK)

    def test_dial_fails_if_the_device_stops_acknowledging(self):
        self.check_transfer(controller._upload_main_display_image, protocol.MAIN_IMG_SIZE,
                            stop_after=2 * protocol.CHUNK)
