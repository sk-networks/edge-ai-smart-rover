"""Hardware abstraction layer for Raspberry Pi 4B / 5 and laptop simulation."""

from __future__ import annotations

import logging
import random
import time
from typing import Protocol

from src.config import GpioConfig, MotionConfig, SprayConfig
from src.models import SensorReading

logger = logging.getLogger(__name__)


class HardwareInterface(Protocol):
    """Unified interface for motors, spray pump relay, and environmental sensors."""

    def setup(self) -> None:
        ...

    def set_drive(self, duty_cycle: float) -> None:
        """Drive forward at given PWM duty cycle [0..100]. 0 stops all motors."""
        ...

    def stop_motors(self) -> None:
        ...

    def set_pump(self, on: bool, duty_cycle: float = 100.0) -> None:
        ...

    def read_sensors(self) -> SensorReading:
        ...

    def cleanup(self) -> None:
        ...


class MockHardware:
    """In-memory hardware backend for laptop testing, CI, and `--simulate` demos."""

    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)
        self.initialized = False
        self.cleaned_up = False
        self.motor_duty_cycle = 0.0
        self.pump_on = False
        self.pump_duty_cycle = 0.0

    def setup(self) -> None:
        self.initialized = True
        self.stop_motors()
        self.set_pump(False)
        logger.info("[SIM] MockHardware initialized (motors=OFF, pump=OFF)")

    def set_drive(self, duty_cycle: float) -> None:
        self.motor_duty_cycle = max(0.0, min(100.0, duty_cycle))

    def stop_motors(self) -> None:
        self.motor_duty_cycle = 0.0

    def set_pump(self, on: bool, duty_cycle: float = 100.0) -> None:
        self.pump_on = bool(on)
        self.pump_duty_cycle = max(0.0, min(100.0, duty_cycle)) if on else 0.0

    def read_sensors(self) -> SensorReading:
        moisture = round(self._rng.uniform(34.0, 52.0), 1)
        return SensorReading(
            timestamp=time.time(),
            temperature_c=round(self._rng.uniform(27.0, 31.2), 1),
            humidity_pct=round(self._rng.uniform(57.0, 68.0), 1),
            soil_is_wet=(moisture >= 40.0),
            soil_moisture_pct=moisture,
        )

    def cleanup(self) -> None:
        self.stop_motors()
        self.set_pump(False)
        self.cleaned_up = True
        logger.info("[SIM] MockHardware cleaned up safely")


class RaspberryPiHardware:
    """GPIO backend for Raspberry Pi 4B / 5 controlling L298N, 5V relay, DHT, and soil DO."""

    def __init__(
        self,
        gpio_cfg: GpioConfig,
        motion_cfg: MotionConfig,
        spray_cfg: SprayConfig,
    ) -> None:
        self.gpio_cfg = gpio_cfg
        self.motion_cfg = motion_cfg
        self.spray_cfg = spray_cfg
        self._gpio = None
        self._pwm_left = None
        self._pwm_right = None
        self._pwm_pump = None
        self._dht = None

    def setup(self) -> None:
        try:
            import RPi.GPIO as GPIO  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "RPi.GPIO is not installed. Run on Raspberry Pi OS or use `--simulate`."
            ) from exc

        self._gpio = GPIO
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)

        # L298N motor driver pins
        for pin in (
            self.gpio_cfg.left_ena,
            self.gpio_cfg.left_in1,
            self.gpio_cfg.left_in2,
            self.gpio_cfg.right_enb,
            self.gpio_cfg.right_in3,
            self.gpio_cfg.right_in4,
            self.gpio_cfg.pump_pin,
        ):
            GPIO.setup(pin, GPIO.OUT)

        # Soil moisture digital output (LM393 comparator powered at 3.3V!)
        GPIO.setup(self.gpio_cfg.soil_moisture_do_pin, GPIO.IN)

        # Start 1 kHz PWM on L298N enable pins
        self._pwm_left = GPIO.PWM(self.gpio_cfg.left_ena, self.motion_cfg.motor_pwm_freq_hz)
        self._pwm_right = GPIO.PWM(self.gpio_cfg.right_enb, self.motion_cfg.motor_pwm_freq_hz)
        self._pwm_left.start(0.0)
        self._pwm_right.start(0.0)

        # Optional MOSFET PWM mode for pump
        if self.spray_cfg.mode.lower() == "mosfet":
            self._pwm_pump = GPIO.PWM(self.gpio_cfg.pump_pin, 1000)
            self._pwm_pump.start(0.0)
        else:
            self.set_pump(False)

        self.stop_motors()
        self._init_dht()
        logger.info("RaspberryPiHardware initialized on BCM pins")

    def _init_dht(self) -> None:
        try:
            import adafruit_dht  # type: ignore
            import board  # type: ignore

            pin_attr = f"D{self.gpio_cfg.dht_pin}"
            board_pin = getattr(board, pin_attr)
            sensor_cls = (
                adafruit_dht.DHT22
                if self.gpio_cfg.dht_sensor.upper() == "DHT22"
                else adafruit_dht.DHT11
            )
            self._dht = sensor_cls(board_pin)
        except Exception as exc:  # pragma: no cover
            logger.warning("DHT sensor library unavailable (%s); temp/humidity will be None", exc)
            self._dht = None

    def set_drive(self, duty_cycle: float) -> None:
        if self._gpio is None:
            return
        duty = max(0.0, min(100.0, duty_cycle))
        if duty <= 0.0:
            self.stop_motors()
            return
        # Both sides forward
        self._gpio.output(self.gpio_cfg.left_in1, self._gpio.HIGH)
        self._gpio.output(self.gpio_cfg.left_in2, self._gpio.LOW)
        self._gpio.output(self.gpio_cfg.right_in3, self._gpio.HIGH)
        self._gpio.output(self.gpio_cfg.right_in4, self._gpio.LOW)
        if self._pwm_left is not None:
            self._pwm_left.ChangeDutyCycle(duty)
        if self._pwm_right is not None:
            self._pwm_right.ChangeDutyCycle(duty)

    def stop_motors(self) -> None:
        if self._gpio is None:
            return
        if self._pwm_left is not None:
            self._pwm_left.ChangeDutyCycle(0.0)
        if self._pwm_right is not None:
            self._pwm_right.ChangeDutyCycle(0.0)
        for pin in (
            self.gpio_cfg.left_in1,
            self.gpio_cfg.left_in2,
            self.gpio_cfg.right_in3,
            self.gpio_cfg.right_in4,
        ):
            self._gpio.output(pin, self._gpio.LOW)

    def set_pump(self, on: bool, duty_cycle: float = 100.0) -> None:
        if self._gpio is None:
            return
        if self._pwm_pump is not None:
            duty = max(0.0, min(100.0, duty_cycle)) if on else 0.0
            self._pwm_pump.ChangeDutyCycle(duty)
            return
        level = self._gpio.HIGH if (on == self.spray_cfg.active_high) else self._gpio.LOW
        self._gpio.output(self.gpio_cfg.pump_pin, level)

    def read_sensors(self) -> SensorReading:
        temp_c: float | None = None
        humidity: float | None = None
        if self._dht is not None:
            try:
                temp_c = float(self._dht.temperature)
                humidity = float(self._dht.humidity)
            except RuntimeError:
                # DHT sensors frequently raise transient checksum errors; ignore & retry next poll
                pass

        soil_is_wet: bool | None = None
        soil_pct: float | None = None
        if self._gpio is not None:
            raw = self._gpio.input(self.gpio_cfg.soil_moisture_do_pin)
            soil_is_wet = (raw == self._gpio.LOW) if self.gpio_cfg.soil_wet_is_low else (raw == self._gpio.HIGH)
            # Digital comparator provides binary wet/dry state; map to representative % for CSV
            soil_pct = 65.0 if soil_is_wet else 25.0

        return SensorReading(
            timestamp=time.time(),
            temperature_c=temp_c,
            humidity_pct=humidity,
            soil_is_wet=soil_is_wet,
            soil_moisture_pct=soil_pct,
        )

    def cleanup(self) -> None:
        self.stop_motors()
        self.set_pump(False)
        if self._pwm_left is not None:
            self._pwm_left.stop()
        if self._pwm_right is not None:
            self._pwm_right.stop()
        if self._pwm_pump is not None:
            self._pwm_pump.stop()
        if self._dht is not None:
            try:
                self._dht.exit()
            except Exception:  # pragma: no cover
                pass
        if self._gpio is not None:
            self._gpio.cleanup()
        logger.info("RaspberryPiHardware GPIO released cleanly")
