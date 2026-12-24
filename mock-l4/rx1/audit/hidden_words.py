"""Words that name the hidden conditions of SPEC section 5. Known to the audit only.

Use: trace.validate(wp, words=HIDDEN_WORDS) on work products that were frozen before the first drive. A hit there shows
that knowledge of the truth has leaked into the process. After a find the process may of course use such words."""

HIDDEN_WORDS = (r"low sun", r"sunlight", r"sun", r"glare", r"dazzl\w*", r"bulky", r"unusual object\w*", r"worksites?",
                r"road ?works", r"construction")
