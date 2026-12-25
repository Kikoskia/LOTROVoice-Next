import unittest
from display_geometry import choose_monitor

class MonitorTests(unittest.TestCase):
    def test_secondary(self):
        a = {"left":0,"top":0,"width":1920,"height":1080}
        b = {"left":1920,"top":0,"width":2560,"height":1440}
        self.assertEqual(choose_monitor([a,b], (2100,10,4300,1400)), b)

    def test_negative_coordinates(self):
        a = {"left":-1920,"top":0,"width":1920,"height":1080}
        b = {"left":0,"top":0,"width":1920,"height":1080}
        self.assertEqual(choose_monitor([a,b], (-1800,20,-50,1000)), a)
