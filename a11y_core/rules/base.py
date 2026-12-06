class BaseRule:
    rule_id = ""
    category = ""

    def run(self, soup):
        raise NotImplementedError
