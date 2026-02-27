"""
游戏进程检测
- 扫描当前运行进程，匹配已知游戏列表
- 每5秒刷新一次
"""
import psutil
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

# 常见游戏进程名 → 显示名称
KNOWN_GAMES = {
    "csgo.exe": "CS:GO",
    "cs2.exe": "CS2",
    "valorant.exe": "Valorant",
    "r5apex.exe": "Apex Legends",
    "overwatch.exe": "Overwatch",
    "overwatch2.exe": "Overwatch 2",
    "pubg.exe": "PUBG",
    "fortnite.exe": "Fortnite",
    "leagueoflengends.exe": "League of Legends",
    "league of legends.exe": "League of Legends",
    "dota2.exe": "Dota 2",
    "tf2.exe": "Team Fortress 2",
    "hl2.exe": "Half-Life 2",
    "gta5.exe": "GTA V",
    "rdr2.exe": "Red Dead Redemption 2",
    "eldenring.exe": "Elden Ring",
    "sekiro.exe": "Sekiro",
    "darksouls3.exe": "Dark Souls III",
    "minecraft.exe": "Minecraft",
    "javaw.exe": "Minecraft (Java)",
    "destiny2.exe": "Destiny 2",
    "warframe.exe": "Warframe",
    "payday2_win32_release.exe": "Payday 2",
    "rainbow6.exe": "Rainbow Six Siege",
    "battlefieldv.exe": "Battlefield V",
    "bf2042.exe": "Battlefield 2042",
    "cod.exe": "Call of Duty",
    "modernwarfare.exe": "Modern Warfare",
    "blackops4.exe": "Black Ops 4",
    "starcraft2.exe": "StarCraft II",
    "diablo4.exe": "Diablo IV",
    "wow.exe": "World of Warcraft",
    "ffxiv.exe": "Final Fantasy XIV",
    "genshinimpact.exe": "Genshin Impact",
    "honkaistarrail.exe": "Honkai: Star Rail",
    "wutheringwaves.exe": "Wuthering Waves",
    "steam.exe": None,   # 忽略 Steam 本身
}


class GameDetector(QObject):
    game_changed = pyqtSignal(str)   # 游戏名，空字符串表示无游戏

    def __init__(self):
        super().__init__()
        self._current_game = ""
        self._timer = QTimer()
        self._timer.timeout.connect(self._scan)
        self._timer.start(1000)   # 每1秒扫描一次
        self._scan()              # 启动时立即扫描

    def _scan(self):
        found = ""
        try:
            for proc in psutil.process_iter(["name"]):
                name = (proc.info["name"] or "").lower()
                if name in KNOWN_GAMES:
                    display = KNOWN_GAMES[name]
                    if display:
                        found = display
                        break
        except Exception:
            pass

        if found != self._current_game:
            self._current_game = found
            self.game_changed.emit(found)

    def current_game(self) -> str:
        return self._current_game

    def stop(self):
        self._timer.stop()
