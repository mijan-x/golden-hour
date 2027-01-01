# Our review of our own system

Before submitting, teammates attacked the system the way a judge or a thief would, and wrote down what broke. We reproduced each problem that we fixed, and kept a test for it.

## Fixed

| Problem | What we changed | Test |
|---|---|---|
| Two victims paid the same suspect, and both cases counted the same outgoing payment. Money that was still there was missed | Each Taka that leaves an account now counts for one victim only. Cases in a run are traced one at a time | `test_victims_who_share_a_suspect_never_share_the_same_taka` |
| A customer gave only a total. We added up two unrelated payments that fit it, and froze both receivers | We ask the customer. We use a total only if they spoke of several payments, and only one group fits | `test_payments_that_only_add_up_are_never_frozen` |
| A trace stopped at 14 accounts without saying so | The largest amounts come first, and the case says how much was not followed | `test_a_trace_says_when_it_could_not_follow_everything` |
| An error in the log could show a customer's phone number | Errors go through the same filter as messages | `test_errors_in_the_log_hide_phone_numbers` |
| Phone numbers went to the AI provider | They are hidden first. A scanned picture can still contain one | - |

## Known, and not changed

- **A liar can freeze a stranger's money with a first payment and a good story.** Waiting for more proof would stop that. But 8 of our 21 practice freezes (some problems were run twice) rested only on the caller's word, and we judged those thefts to be real. That money would have been lost. The receipt now says when a freeze rests only on the caller's word.
- **A doubtful permanent freeze is lifted only when the account looks innocent,** not as soon as its score drops below the limit.
- **We have no load test.** Events are saved before any work starts, but we haven't measured hundreds at once.
- **Sign-in limits are kept in memory,** so each server copy counts separately.
- **Approving a bank approves every officer who is waiting.**
