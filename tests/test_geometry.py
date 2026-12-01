import random
import unittest

from saferead.geometry import apply, inside, outside, quad, solve_homography


class GeometryTest(unittest.TestCase):
    def test_identity(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        h = solve_homography(square, square)
        for a, b in zip(h, (1, 0, 0, 0, 1, 0, 0, 0)):
            self.assertAlmostEqual(a, b, places=9)

    def test_maps_four_points(self):
        src = [(0, 0), (1, 0), (1, 1), (0, 1)]
        dst = [(12.5, 30), (400, 18), (430, 300), (5, 280)]
        h = solve_homography(src, dst)
        for (x, y), (u, v) in zip(src, dst):
            px, py = apply(h, x, y)
            self.assertAlmostEqual(px, u, places=6)
            self.assertAlmostEqual(py, v, places=6)

    def test_inverse_roundtrip(self):
        src = [(118, 61), (602, 61), (602, 400), (118, 400)]
        dst = [(170, 90), (560, 70), (620, 420), (100, 380)]
        forward, backward = solve_homography(src, dst), solve_homography(dst, src)
        rng = random.Random(1)
        for _ in range(10):
            x, y = rng.uniform(100, 600), rng.uniform(50, 400)
            bx, by = apply(backward, *apply(forward, x, y))
            self.assertAlmostEqual(bx, x, places=6)
            self.assertAlmostEqual(by, y, places=6)

    def test_inside_outside(self):
        h = solve_homography([(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        size = (720, 480)
        self.assertTrue(inside(quad(h, [10, 10, 20, 20]), size))
        self.assertTrue(outside(quad(h, [-30, 10, -5, 20]), size))
        straddle = quad(h, [-5, 10, 5, 20])
        self.assertFalse(inside(straddle, size))
        self.assertFalse(outside(straddle, size))
        self.assertEqual(len(quad(h, [0, 0, 4, 4])), 4)

    def test_outside_margin(self):
        h = solve_homography([(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        near = quad(h, [-20, 10, -1, 20])
        self.assertTrue(outside(near, (720, 480)))
        self.assertFalse(outside(near, (720, 480), 2))
        self.assertTrue(outside(quad(h, [-20, 10, -3, 20]), (720, 480), 2))


if __name__ == "__main__":
    unittest.main()
