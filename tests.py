"""KRR-A17: 15 Test Cases for the Warehouse Planner"""
import warehouse_planner as wp


def run_test(test_number, description, test_function):
    """Run one test and print PASS/FAIL."""
    try:
        passed, detail = test_function()
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] Test {test_number:02d}: {description}")
        print(f"         -> {detail}")
    except Exception as error:
        print(f"[ERROR] Test {test_number:02d}: {description}")
        print(f"         -> {error}")


# --- ORIGINAL 12 TESTS ---

def test_01():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    passed = my_plan is not None and len(my_plan) > 0
    return passed, f"plan length = {len(my_plan) if my_plan else 0}"


def test_02():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.replan(initial, goal, newly_blocked_cells=[(0, 1)])
    passed = my_plan is not None and len(my_plan) > 0
    return passed, f"detour plan length = {len(my_plan) if my_plan else 'None'}"


def test_03():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.replan(initial, goal,
                        newly_blocked_cells=[(1, 3), (2, 2), (3, 3)])
    passed = my_plan is None
    return passed, "no plan found (as expected)"


def test_04():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    already_done_state = initial | goal
    my_plan = wp.plan(already_done_state, goal)
    passed = my_plan == []
    return passed, f"plan is empty list = {my_plan == []}"


def test_05():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    has_pick = any("pick" in str(action) for action in (my_plan or []))
    return has_pick, f"pick action present = {has_pick}"


def test_06():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    has_place = any("place" in str(action) for action in (my_plan or []))
    return has_place, f"place action present = {has_place}"


def test_07():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    first_is_move = bool(my_plan) and "move" in str(my_plan[0])
    return first_is_move, f"first action = {my_plan[0] if my_plan else 'None'}"


def test_08():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    last_is_place = (bool(my_plan)
                     and "place" in str(my_plan[-1])
                     and "loc_2_3" in str(my_plan[-1]))
    return last_is_place, f"last action = {my_plan[-1] if my_plan else 'None'}"


def test_09():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    original = wp.plan(initial, goal)
    alternative = wp.replan(initial, goal, newly_blocked_cells=[(1, 2)])
    paths_differ = (alternative is not None
                    and str(alternative) != str(original))
    return paths_differ, (f"original={len(original)} steps, "
                          f"alternative={len(alternative) if alternative else 'None'} steps")


def test_10():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    state_without_item = frozenset(
        fact for fact in initial if not fact.startswith("item_at")
    )
    my_plan = wp.plan(state_without_item, goal)
    return my_plan is None, "no item -> no plan (as expected)"


def test_11():
    initial = wp.build_initial_state()
    for fact in initial:
        if fact.startswith("connected("):
            inner = fact[len("connected("):-1]
            loc_a, loc_b = inner.split(",")
            reverse = f"connected({loc_b},{loc_a})"
            if reverse not in initial:
                return False, f"missing reverse: {reverse}"
    return True, "all connectivity facts are symmetric"


def test_12():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    my_plan = wp.plan(initial, goal)
    length_ok = my_plan is not None and len(my_plan) == 7
    return length_ok, f"plan length = {len(my_plan) if my_plan else 0} (expected 7)"


# --- 3 NEW TESTS (13-15) ---

def test_13():
    """Multiple cells blocked -> still finds a valid plan (or None)."""
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    plan = wp.replan(initial, goal,
                     newly_blocked_cells=[(1, 2), (2, 2)])
    # Either valid plan or None (if unreachable), but no crash
    valid = plan is None or (isinstance(plan, list) and len(plan) > 0)
    return valid, f"multi-block plan length = {len(plan) if plan else 'None'}"


def test_14():
    """Protection: cannot block E or D cells -> raises ValueError."""
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    try:
        wp.replan(initial, goal, newly_blocked_cells=[(0, 0)])
        return False, "ERROR: entrance block should have raised ValueError"
    except ValueError as e:
        return True, f"correctly raised: {e}"


def test_15():
    """Chained replanning: block cell 1, then block cell 2, both work."""
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    plan1 = wp.plan(initial, goal)
    # Execute 2 steps
    state = plan1[1].apply(plan1[0].apply(initial))
    # Replan with (1,2) blocked
    plan2 = wp.replan(state, goal, newly_blocked_cells=[(1, 2)])
    if plan2 is None:
        return False, "first replan returned None unexpectedly"
    # Execute 1 more step from plan2
    state2 = plan2[0].apply(state)
    # Replan again with (1,2)+(2,2) blocked
    plan3 = wp.replan(state2, goal,
                      newly_blocked_cells=[(1, 2), (2, 2)])
    ok = plan3 is None or (isinstance(plan3, list) and len(plan3) > 0)
    return ok, f"chained replan -> plan3 length = {len(plan3) if plan3 else 'None'}"


if __name__ == "__main__":
    print("=" * 60)
    print("  KRR-A17: WAREHOUSE PLANNER — 15 TEST CASES")
    print("=" * 60)

    tests = [
        (1,  "Simple direct path",                test_01),
        (2,  "Detour after one cell blocked",     test_02),
        (3,  "No plan when all routes blocked",   test_03),
        (4,  "Goal already satisfied",            test_04),
        (5,  "Plan contains pick action",         test_05),
        (6,  "Plan contains place action",        test_06),
        (7,  "First action is a move",            test_07),
        (8,  "Last action is place at delivery",  test_08),
        (9,  "Replanning gives a different path", test_09),
        (10, "No shelf -> no plan",               test_10),
        (11, "Connectivity is symmetric",         test_11),
        (12, "Plan length is exactly 7",          test_12),
        (13, "Multiple cells blocked",            test_13),
        (14, "Cannot block E/D (validation)",     test_14),
        (15, "Chained replanning works",          test_15),
    ]

    for number, description, function in tests:
        run_test(number, description, function)

    print("=" * 60)
    print("  Test run complete.")
    print("=" * 60)