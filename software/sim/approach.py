"""Reference approach for one uninterrupted, regularly sampled closing cycle."""


class NoContact(ValueError):
    """The third sample at maximum travel did not complete a contact streak."""


class Approach:
    def __init__(self):
        self.command = 0
        self.above = 0
        self.at_limit = 0
        self.confirmed = False

    def step(self, adc):
        """Read before moving. The sample that first requests 600 is still at 590."""
        if self.at_limit >= 3:
            raise NoContact("NO_CONTACT at maximum closure")
        if self.confirmed:
            return self.command
        self.above = self.above + 1 if adc >= 300 else 0
        if self.above == 3:
            self.confirmed = True
        elif self.command < 600:
            self.command += 10
        else:
            self.at_limit += 1
            if self.at_limit == 3:
                raise NoContact("NO_CONTACT at maximum closure")
        return self.command
