import unittest

from fnf_vocalremover.core import channel_assignment_indices, format_duration, safe_song_name


class SafeSongNameTests(unittest.TestCase):
    def test_keeps_fnf_friendly_names(self):
        self.assertEqual(safe_song_name("tutorial-remix_2"), "tutorial-remix_2")

    def test_removes_path_and_special_characters(self):
        result = safe_song_name("../../Mi canción!!")
        self.assertNotIn("/", result)
        self.assertNotIn("\\", result)
        self.assertEqual(result, "Mi-cancion")

    def test_empty_input_is_empty(self):
        self.assertEqual(safe_song_name(" !!! "), "")

    def test_limits_name_length(self):
        self.assertLessEqual(len(safe_song_name("a" * 100)), 64)


class FormatDurationTests(unittest.TestCase):
    def test_minutes_and_seconds(self):
        self.assertEqual(format_duration(125), "2:05")

    def test_hours(self):
        self.assertEqual(format_duration(3661), "1:01:01")


class ChannelAssignmentTests(unittest.TestCase):
    def test_default_maps_right_to_player_and_left_to_opponent(self):
        player, opponent = channel_assignment_indices(
            "Izquierda = Oponente / Derecha = Jugador"
        )
        self.assertEqual((player, opponent), (1, 0))

    def test_reverse_assignment(self):
        player, opponent = channel_assignment_indices(
            "Izquierda = Jugador / Derecha = Oponente"
        )
        self.assertEqual((player, opponent), (0, 1))

    def test_unknown_assignment_is_rejected(self):
        with self.assertRaises(ValueError):
            channel_assignment_indices("Ambos al centro")


if __name__ == "__main__":
    unittest.main()
