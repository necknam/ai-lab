"""창고 재고. 먼저 상하는 것부터 내보내고, 예약과 폐기를 함께 관리한다."""


class Shortage(Exception):
    """재고가 모자람. missing은 모자란 개수."""

    def __init__(self, item, missing):
        super().__init__(f"{item}: {missing}개 부족")
        self.item, self.missing = item, missing


class Warehouse:
    def __init__(self, safety=None):
        self.lots = {}      # 품목 → [[유통기한, 개수, 원가], ...] 유통기한 순
        self.reserved = {}  # 주문 번호 → {품목: 개수}
        self.safety = safety or {}

    def receive(self, item, count, expires, cost):
        """입고. 유통기한과 원가가 같은 묶음은 합친다."""
        if count <= 0:
            raise ValueError("개수는 1개 이상이어야 합니다")
        lots = self.lots.setdefault(item, [])
        for lot in lots:
            if lot[0] == expires and lot[2] == cost:
                lot[1] += count
                return
        lots.append([expires, count, cost])
        lots.sort(key=lambda lot: (lot[0], lot[2]))

    def on_hand(self, item, today):
        """유통기한 당일까지 쓸 수 있는 개수."""
        return sum(n for expires, n, _ in self.lots.get(item, []) if expires >= today)

    def held(self, item):
        return sum(order.get(item, 0) for order in self.reserved.values())

    def available(self, item, today):
        return max(0, self.on_hand(item, today) - self.held(item))

    def reserve(self, order_id, wanted, today):
        """모든 품목이 충분할 때만 예약한다. 하나라도 모자라면 아무것도 예약하지 않는다."""
        if order_id in self.reserved:
            raise ValueError("이미 있는 주문입니다")
        for item, count in wanted.items():
            free = self.available(item, today)
            if count > free:
                raise Shortage(item, count - free)
        self.reserved[order_id] = dict(wanted)

    def cancel(self, order_id):
        return self.reserved.pop(order_id, None) is not None

    def ship(self, order_id, today):
        """예약을 내보내고 원가 합계를 돌려준다. 유통기한이 가까운 것부터, 지난 것은 건너뛴다."""
        wanted = self.reserved[order_id]
        for item, count in wanted.items():
            if self.on_hand(item, today) < count:
                raise Shortage(item, count - self.on_hand(item, today))
        del self.reserved[order_id]
        total = 0
        for item, count in wanted.items():
            for lot in self.lots[item]:
                if lot[0] < today:
                    continue
                used = min(lot[1], count)
                lot[1] -= used
                count -= used
                total += used * lot[2]
                if count == 0:
                    break
            self.lots[item] = [lot for lot in self.lots[item] if lot[1] > 0]
        return total

    def discard(self, today):
        """유통기한이 지난 것을 버리고 품목별 (개수, 손실 금액)을 돌려준다."""
        out = {}
        for item, lots in self.lots.items():
            old = [lot for lot in lots if lot[0] < today]
            if old:
                out[item] = (sum(lot[1] for lot in old), sum(lot[1] * lot[2] for lot in old))
                self.lots[item] = [lot for lot in lots if lot[0] >= today]
        return out

    def reorder(self, today, pack=1):
        """안전 재고보다 적은 품목의 주문량. 안전 재고의 두 배까지 채우고, pack 단위로 올림한다."""
        out = {}
        for item, level in self.safety.items():
            free = self.available(item, today)
            if free < level:
                need = level * 2 - free
                out[item] = (need + pack - 1) // pack * pack
        return out
