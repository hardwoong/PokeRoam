"""My friend profile is only uploaded after the user starts sharing. No test here touches the network."""
import json
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from pokeroam.friend_sync import FriendProfile, FriendRoamingPet, FriendShareConfig, FriendSyncService, decode_box, encode_box
from pokeroam.game_state import GameStore

OLD_SHARE = {
    "nickname": "레드", "friendCode": "ABC234", "deviceSecret": "0123456789abcdef0123",
    "autoPublish": True, "shareTokens": True, "lastPublishedAt": 1766000000,
}


class SharingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state.json"
        self.sent, self.codes, self.later, self.fails, self.hold = [], [], [], False, False

        def publish(_service, profile, code, secret, may_take_new_code=True):
            while self.hold:
                time.sleep(.005)
            self.sent.append(profile.to_dict())
            self.codes.append(code)
            if self.fails:
                raise RuntimeError("offline")
            return code

        def offline(*_args, **_kwargs):
            raise OSError("offline")

        for p in (patch.object(FriendSyncService, "publish_to_worker", publish),
                  patch.object(FriendSyncService, "load_token", lambda _self: ""),
                  patch.object(FriendSyncService, "save_token", lambda _self, _token: None),
                  patch("urllib.request.urlopen", offline)):
            p.start()
            self.addCleanup(p.stop)
        self.store = self.open()

    def open(self):
        store = GameStore(self.path)
        store.main_thread_invoke = self.later.append
        return store

    def settle(self, store=None):
        store, end = store or self.store, time.monotonic() + 5
        while (store.is_publishing_profile or self.later) and time.monotonic() < end:
            while self.later:
                self.later.pop(0)()
            time.sleep(.002)
        self.assertFalse(store.is_publishing_profile)

    def assert_empty(self, profile):
        self.assertEqual((profile["nickname"], profile["roaming"]), ("트레이너", []))
        self.assertEqual([profile[k] for k in ("discoveredCount", "shinyCount", "totalOwned")], [0, 0, 0])
        self.assertFalse({"todayTokens", "totalTokens", "box"} & set(profile))

    def test_old_saves_do_not_share(self):
        for published in (True, False):
            old = {k: v for k, v in OLD_SHARE.items() if published or k != "lastPublishedAt"}
            share = FriendShareConfig.from_dict(old)
            self.assertFalse(share.sharing_enabled)
            self.assertEqual((share.friend_code, share.device_secret, share.nickname, share.share_tokens),
                             ("ABC234", "0123456789abcdef0123", "레드", True))
            self.assertEqual(share.last_published_at is not None, published)
            written = share.to_dict()
            # A version before 2.0 that reads this save must stay quiet as well
            self.assertIs(written["autoPublish"], False)
            self.assertIs(written["sharingEnabled"], False)

    def test_updated_save_keeps_everything_else(self):
        self.store.coins = 77
        self.store.save_now()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        owned = data["owned"]
        data["friendShare"] = dict(OLD_SHARE)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        store = self.open()
        store.sync_with_network()
        store.save_now()
        self.settle(store)
        after = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual((after["coins"], after["owned"], self.sent), (77, owned, []))
        self.assertEqual(after["friendShare"]["friendCode"], "ABC234")
        # What the old version uploaded can be emptied without turning sharing on
        store.clear_shared_profile()
        self.settle(store)
        self.assertEqual(len(self.sent), 1)
        self.assert_empty(self.sent[0])
        self.assertFalse(store.friend_share.sharing_enabled)
        self.assertIsNone(store.friend_share.last_published_at)

    def test_nothing_before_start_or_after_stop(self):
        s = self.store
        def use():
            s.sync_with_network()
            s.publish_my_profile()
            s.update_friend_share_config("그린", share_tokens=True)
            s.toggle_roaming(s.owned[0].id)
            s.toggle_roaming(s.owned[0].id)
            s.add_friend("ZZZ999")
            self.settle()
        use()
        self.assertEqual(self.sent, [])
        s.update_friend_share_config("그린", share_tokens=False)
        s.start_sharing()
        self.settle()
        self.assertEqual((len(self.sent), self.sent[0]["nickname"]), (1, "그린"))
        self.assertTrue(self.sent[0]["roaming"])
        self.assertNotIn("todayTokens", self.sent[0])
        s.stop_sharing()
        self.assertFalse(s.friend_share.sharing_enabled)
        self.settle()
        self.assert_empty(self.sent[-1])
        self.assertIsNone(s.friend_share.last_published_at)
        use()
        self.assertEqual(len(self.sent), 2)

    def test_box_code(self):
        """The same text is checked in MiniGameSelfTest.swift."""
        pets = [FriendRoamingPet(25, 12, "male"), FriendRoamingPet(6, 50, "female", True, "mega_0001"), FriendRoamingPet(132, 100)]
        self.assertEqual(encode_box(pets), "25m12,6fs50~mega_0001,132n100")
        self.assertEqual(decode_box("25m12,6fs50~mega_0001,132n100"), pets)
        bad = ",,~,m,25,25m,25m0,25m101,25x5,-25m5,99999m5,25ms,25m5s,~mega_0001,가m5,25m٣,25m7"
        self.assertEqual(decode_box(bad), [FriendRoamingPet(25, 7, "male")])
        self.assertEqual(len(decode_box("25m7," * 100_000)), 800)
        text = encode_box(pets[1:2] * 1000)
        self.assertLessEqual(len(text), 4000)
        self.assertGreater(len(decode_box(text)), 200)
        self.assertIsNone(FriendProfile.from_dict({"box": 5}).box)

    def test_box_is_shown_only_after_agreeing(self):
        s = self.store
        first = s.owned[0]
        s.owned = [replace(first, id=str(i), species_id=species, growth_ep=ep, is_roaming=i == 1, is_shiny=i == 2, active_form_id=form)
                   for i, (species, ep, form) in enumerate([(10, 0, None), (25, 5_000, None), (6, 90_000, "mega_0001")])]

        def upload():
            s.publish_my_profile()
            self.settle()
            return FriendProfile.from_dict(self.sent[-1])

        # Unless I choose otherwise, friends see the roaming party alone
        s.friend_share = FriendShareConfig.from_dict({"sharingEnabled": True})
        p = upload()
        self.assertEqual((s.friend_share.share_box, p.box, len(p.roaming), p.hidden_count), (None, None, 1, 2))
        s.update_friend_share_config("그린", share_box=True)
        p = upload()
        self.assertEqual([(x.species_id, x.is_shiny, x.active_form_id) for x in p.box_pets], [(6, True, "mega_0001"), (10, False, None)])
        self.assertEqual(p.hidden_count, 0)
        s.update_friend_share_config("그린", share_box=False)
        self.assertIsNone(upload().box)
        self.assertIs(self.open().friend_share.share_box, False)
        s.start_sharing()
        self.settle()
        self.assertIs(s.friend_share.share_box, False)
        self.restore(shareBox=True)
        self.assertIs(s.friend_share.share_box, False)

        # New sharing shows the roaming party only. With everything shown, the largest profile still fits.
        s.friend_share = FriendShareConfig(nickname="가" * 24, share_tokens=True)
        s.owned = [replace(first, id=str(i), species_id=6, growth_ep=1e9, is_roaming=i < 30, is_shiny=True, active_form_id="mega_0001") for i in range(900)]
        s.start_sharing()
        self.settle()
        self.assertIsNone(FriendProfile.from_dict(self.sent[-1]).box)
        s.update_friend_share_config("가" * 24, share_box=True)
        p = upload()
        self.assertEqual(len(p.roaming), 12)
        self.assertGreater(len(p.box_pets), 200)
        self.assertGreater(p.hidden_count, 0)
        self.assertLess(len(json.dumps(self.sent[-1])), 6144)
        s.stop_sharing()
        self.settle()
        self.assert_empty(self.sent[-1])

    def test_a_friends_whole_list_counts_as_seen(self):
        s = self.store
        s.seen_species_ids -= {150, 151}
        s.discovered_species_ids -= {150, 151}
        s._record_seen_from_profile(FriendProfile("레드", "macos", 0, 2, 0, 2, [FriendRoamingPet(150, 5)], box="151n7"))
        self.assertTrue({150, 151} <= s.seen_species_ids)

    def test_changes_go_up_by_themselves(self):
        s, waiting = self.store, []
        s.owned = [replace(s.owned[0], id=str(i), species_id=species, is_roaming=i == 0) for i, species in enumerate((25, 133, 94, 6, 9))]
        s.save_now()
        s.start_sharing()
        self.settle()
        s.call_later = lambda seconds, run: waiting.append((seconds, run))

        def pass_time():
            due, waiting[:] = waiting[:], []
            for _, run in due:
                run()
            self.settle()
            return [seconds for seconds, _ in due]

        def sent_since(action):
            before = len(self.sent)
            action()
            pass_time()
            self.assertEqual(self.sent[-1]["roaming"], s.build_my_friend_profile().to_dict()["roaming"])
            return len(self.sent) - before

        def several():
            for p in s.owned[1:]:
                s.toggle_roaming(p.id)
            s.set_lead_pokemon(s.owned[4].id)

        self.assertEqual(sent_since(several), 1)  # together
        self.assertEqual(sent_since(lambda: s.toggle_roaming(s.owned[1].id)), 1)  # right after an upload

        def new_form():
            next(p for p in s.owned if p.species_id == 6).active_form_id = "mega_0001"
            s.save_now()

        self.assertEqual(sent_since(new_form), 1)

        def small():
            s.coins += 1
            s.owned[0].steps_walked += 5
            s.save_now()

        self.assertEqual(sent_since(small), 0)
        s.owned[0].growth_ep += 50_000
        count = len(self.sent)
        s.sync_with_network()  # a new level goes up with the next check, however soon that is
        self.settle()
        self.assertEqual(len(self.sent), count + 1)

        # A change while an upload is on its way follows it
        self.hold = True
        s.toggle_roaming(s.owned[0].id)
        waiting.pop()[1]()
        self.assertTrue(s.is_publishing_profile)
        s.toggle_roaming(s.owned[0].id)
        waiting.pop()[1]()
        self.hold = False
        self.settle()
        self.assertEqual(sent_since(lambda: None), 1)

        # A failed one is tried again after a while
        self.fails = True
        s.toggle_roaming(s.owned[0].id)
        pass_time()
        self.fails = False
        self.assertEqual(sent_since(lambda: self.assertEqual([seconds for seconds, _ in waiting], [60])), 1)
        self.assertEqual(waiting, [])
        s.stop_sharing()
        self.settle()
        count = len(self.sent)
        s.toggle_roaming(s.owned[0].id)
        pass_time()
        self.assertEqual(len(self.sent), count)

    def test_stop_during_upload(self):
        self.hold = True
        self.store.start_sharing()
        self.store.stop_sharing()
        self.hold = False
        self.settle()
        self.assertEqual([bool(p["roaming"]) for p in self.sent], [True, False])
        self.assertIsNone(self.store.friend_share.last_published_at)
        self.hold = True
        self.store.start_sharing()
        self.store.stop_sharing()
        self.store.start_sharing()
        self.hold = False
        self.settle()
        self.assertTrue(self.store.friend_share.sharing_enabled and self.sent[-1]["roaming"])

    def restore(self, store=None, settle=True, **share):
        """Loads a cloud save from another computer that shares, token counts included."""
        s = store or self.store
        save = json.loads(json.dumps(s._serialize_state_dict()))
        save["friendShare"] = {**OLD_SHARE, "sharingEnabled": True, **share}
        with patch.object(FriendSyncService, "load_token", lambda _self: "x"), \
             patch.object(FriendSyncService, "pull_cloud_save", lambda _self, _gid, _token: ("gist", save)):
            s.pull_cloud_save()
            end = time.monotonic() + 5
            while s.is_cloud_syncing and time.monotonic() < end:
                while self.later:
                    self.later.pop(0)()
                time.sleep(.002)
        self.assertFalse(s.is_cloud_syncing)
        if settle:
            self.settle(s)

    def uploads(self, code):
        """What was sent under a code, in order: True for a profile, False for an empty one."""
        return [bool(p["roaming"]) for p, c in zip(self.sent, self.codes) if c == code]

    def test_restore_keeps_the_choices_of_this_computer(self):
        s = self.store
        self.restore()
        self.assertEqual((s.friend_share.friend_code, self.sent), ("ABC234", []))
        self.assertFalse(s.friend_share.sharing_enabled or s.friend_share.share_tokens)
        s.start_sharing()
        self.settle()
        self.restore(friendCode="XYZ789", deviceSecret="f" * 32)
        self.assertFalse(s.friend_share.share_tokens)
        self.assertFalse(any({"todayTokens", "totalTokens"} & set(p) for p in self.sent))
        self.assertEqual((self.uploads("ABC234"), self.uploads("XYZ789")), ([True, False], [True]))
        self.assertEqual(s.friend_share.abandoned_profiles, [])
        s.update_friend_share_config("그린", share_tokens=True)
        self.restore(friendCode="XYZ789", deviceSecret="f" * 32, shareTokens=False)
        self.assertIn("totalTokens", self.sent[-1])

    def test_earlier_code_is_emptied_until_it_works(self):
        s = self.store
        s.start_sharing()
        self.settle()
        first = (s.friend_share.friend_code, s.friend_share.device_secret)
        self.fails = True
        self.restore()
        self.assertEqual(s.friend_share.abandoned_profiles, [first])
        s.sync_with_network()
        self.settle()
        self.restore(friendCode="XYZ789", deviceSecret="f" * 32)
        self.assertEqual({c for c, _ in s.friend_share.abandoned_profiles}, {first[0], "ABC234"})
        # It survives a restart, and the next sync that gets through finishes the job
        reopened = self.open()
        self.assertEqual(reopened.friend_share.abandoned_profiles, s.friend_share.abandoned_profiles)
        self.fails = False
        self.sent.clear(), self.codes.clear()
        reopened.sync_with_network()
        self.settle(reopened)
        self.assertEqual((self.uploads(first[0]), self.uploads("ABC234")), ([False], [False]))
        self.assertEqual(self.open().friend_share.abandoned_profiles, [])
        self.assertTrue(reopened.friend_share.sharing_enabled)

    def test_code_in_use_again_is_not_emptied(self):
        s = self.store
        self.restore()
        s.start_sharing()
        self.settle()
        self.fails = True
        self.restore(friendCode="XYZ789", deviceSecret="f" * 32)
        self.fails = False
        self.restore(lastPublishedAt=None)
        self.assertEqual((s.friend_share.friend_code, s.friend_share.abandoned_profiles), ("ABC234", []))
        self.assertTrue(self.uploads("ABC234")[-1])
        # Restoring the same code does not forget that the server still has a profile
        s.friend_share.sharing_enabled = False
        self.restore(lastPublishedAt=None)
        self.assertIsNotNone(s.friend_share.last_published_at)

    def test_code_back_in_use_while_the_list_is_worked_off(self):
        secret = OLD_SHARE["deviceSecret"]
        # Number 0 is already on its way when the save arrives, so a new upload has to follow it
        for sharing, back, expected in ((True, 1, [True]), (False, 1, []), (True, 0, [False, True])):
            with self.subTest(sharing=sharing, back=back):
                s = self.store
                codes = ["ABA234", "BAB234"]
                s.friend_share = FriendShareConfig(
                    sharing_enabled=sharing, abandoned_profiles=[(c, secret) for c in codes])
                self.sent.clear(), self.codes.clear()
                self.hold = True
                s.empty_abandoned_profiles()
                self.restore(settle=False, friendCode=codes[back])
                self.hold = False
                self.settle()
                self.assertEqual(self.uploads(codes[back]), expected)
                self.assertEqual(self.uploads(codes[1 - back]), [False])
                self.assertEqual(s.friend_share.abandoned_profiles, [])

    def test_stop_does_not_wait_for_the_whole_list(self):
        s = self.store
        s.start_sharing()
        self.settle()
        s.friend_share.abandoned_profiles = [("ABA234", "a" * 16), ("BAB234", "b" * 16)]
        self.sent.clear(), self.codes.clear()
        self.hold = True
        s.empty_abandoned_profiles()
        s.stop_sharing()
        self.hold = False
        self.settle()
        self.assertEqual(self.codes, ["ABA234", s.friend_share.friend_code, "BAB234"])
        self.assertFalse(any(p["roaming"] for p in self.sent))

    def test_the_list_belongs_to_this_computer(self):
        s, self.fails, pushed = self.store, True, []
        todo = ("TQD234", "a" * 16)
        s.friend_share.abandoned_profiles = [todo]
        with patch.object(FriendSyncService, "load_token", lambda _self: "x"), \
             patch.object(FriendSyncService, "push_cloud_save", lambda _self, data, _gid, _token: pushed.append(data) or "gist"):
            s.push_cloud_save()
            end = time.monotonic() + 5
            while s.is_cloud_syncing and time.monotonic() < end:
                while self.later:
                    self.later.pop(0)()
                time.sleep(.002)
        share = json.loads(pushed[0])["friendShare"]
        self.assertNotIn("abandonedProfiles", share)
        self.assertEqual(share["friendCode"], s.friend_share.friend_code)
        # An old backup that still lists a finished one neither adds it nor drops what is left to do here
        self.restore(abandonedProfiles=[{"code": "DNE234", "secret": "b" * 16}])
        self.assertEqual((s.friend_share.abandoned_profiles, self.codes), ([todo], ["TQD234"]))
        self.assertEqual(self.open().friend_share.abandoned_profiles, [todo])

    def test_code_changes_during_an_upload(self):
        for stopped in (False, True):
            with self.subTest(stopped=stopped):
                s = self.store
                s.friend_share = FriendShareConfig()
                first = s.friend_share.friend_code
                self.sent.clear(), self.codes.clear()
                self.hold = True
                s.start_sharing()
                if stopped:
                    s.stop_sharing()
                self.restore(settle=False)
                self.hold = False
                self.settle()
                self.assertEqual(self.uploads(first), [True, False])
                self.assertEqual(self.uploads("ABC234"), [] if stopped else [True])
                self.assertEqual(s.friend_share.abandoned_profiles, [])

    def test_damaged_list_does_not_break_the_save(self):
        for bad in (None, "x", [1, {"code": "A"}, None], {}):
            self.assertEqual(FriendShareConfig.from_dict({**OLD_SHARE, "abandonedProfiles": bad}).abandoned_profiles, [])

    def test_failures_are_remembered(self):
        s, self.fails = self.store, True
        s.start_sharing()
        self.settle()
        self.assertTrue(s.friend_share.sharing_enabled)
        self.assertIsNone(s.friend_share.last_published_at)
        s.stop_sharing()
        self.settle()
        reopened = self.open()
        self.assertFalse(reopened.friend_share.sharing_enabled)
        self.assertIsNotNone(reopened.friend_share.last_published_at)
        self.fails = False
        reopened.clear_shared_profile()
        self.settle(reopened)
        self.assert_empty(self.sent[-1])
        self.assertIsNone(reopened.friend_share.last_published_at)


if __name__ == "__main__":
    unittest.main()
