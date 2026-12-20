import time


class PostureMonitor:
    """
    Tracks HOW LONG bad posture has persisted, and decides when to
    fire an alert. This is what prevents alerts from firing on
    brief, normal movements — like reaching for your coffee.
    """

    def __init__(self, persistence_seconds=10):
        self.persistence_seconds = persistence_seconds
        self.bad_posture_since = None   # None = currently fine
        self.alert_active = False

    def update(self, violations):
        """
        Call once per frame with the current violations dict.
        Returns True exactly on the frame a NEW alert should fire.
        """
        now = time.time()

        if not violations:
            self.bad_posture_since = None
            self.alert_active = False
            return False

        if self.bad_posture_since is None:
            self.bad_posture_since = now
            return False

        duration = now - self.bad_posture_since

        if duration >= self.persistence_seconds and not self.alert_active:
            self.alert_active = True
            return True

        return False