# Customers always know where their money is, and get it back
*Draft PRD for Paytm, written by an agent from public reviews. A person has to approve it.*

**Problem.** Paytm customers send money, pay a shop or buy a recharge. The money leaves their account, but the payment does not arrive. They describe unclear statuses, late refunds and no one to ask, sometimes with rent or a power bill at stake. One reviewer paid again while the first payment was still processing, and says both amounts were taken.

**Evidence**
- This is our top-ranked problem: 16% of complaints with a named problem are about it. Missing cashback is more common, at 19%, but here people are missing their own money.
- Among reviews that name a length of time, the median is 3 days, and 36% say a week or longer. Among those that name an amount, the median is ₹1,000.
- Paytm replied publicly to 88% of these reviews, in a median of 26 minutes. But 99% of those replies open with a stock sentence.
- A customer with no refund and no way to complain: “I have lost money from my wallet for an unsuccessful transaction,but I couldn't get the refund after ten days, and can't make complaint through 24/7 support, because they don't have appropriate options,and can't connect to a customer care executive”

**Goal.** When money leaves an account and the payment does not arrive, the customer can see what is happening, and gets it delivered or refunded by a stated date without having to chase.

**Requirements**
1. **Must:** The customer can open any payment and see whether the money has left their account, whether it has arrived, and whether a refund has started.
2. **Must:** Every stuck payment shows a date by which it will arrive or be refunded. If it has not arrived by then, the refund starts without the customer asking.
3. **Must:** The customer can report a stuck payment from that payment's page, and reach a person if the date is missed.
4. **Should:** A customer who tries to repeat a payment that is still processing is warned first, and can choose to wait or go ahead.
5. **Should:** The customer gets a message whenever the status or date changes, and can see the latest reply to their report.

**How we will know**
- Main: Share of payments where money left the account but was neither delivered nor refunded a day later. The payments data team must measure the starting value first. Proposed target: Half the starting value within 6 months
- Must not get worse: Share of all payments that succeed at the first try. Proposed target: No lower than the starting value
- Must not get worse: Share of refunded payments that also reach the receiver. Proposed target: No higher than the starting value

**Not doing**
- Missing cashback and referral rewards. They are a separate problem and need their own document.
- Faster or reworded public replies to app reviews. Replies are already quick.

**Open questions**
- Where do payments get stuck: at Paytm, the bank or the receiver? Payments engineering and partner banks can trace this.
- What refund date can we promise for each payment type? Finance, legal and partner banks need to agree it.
- These reviews are several years old. How often does this happen today, and for which payments? The payments data team can check; 35% of the reviews read closely do not say what the payment was for.
