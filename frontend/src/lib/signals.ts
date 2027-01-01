import { words } from './format'

/** Short names for the facts that the backend weighs. An unknown one is shown by its own code. */
const NAMES: Record<string, string> = {
  FROM_SUSPECT: 'Money came from a suspect account',
  LEFT_QUICKLY: 'Money left soon after arriving',
  UNUSUAL_INCOME: 'Unusually high income tonight',
  NEW_SENDER: 'Sender never seen before',
  LARGE_PAYMENT: 'Payment too large for the account',
  MANY_STRANGERS: 'Many new senders in one night',
  STORY_UNAUTHORISED: 'Owner did not make the payment',
  STORY_DECEIVED: 'Owner was tricked into paying',
  CASHED_OUT: 'Money was taken out as cash',
  KEPT_A_CUT: 'A small cut stayed behind',
  CORRECTION: 'An officer corrected a similar case',
  KNOWN_SENDER: 'Sender and account know each other',
  STORY_FITS: 'The story fits the records',
  STORY_REPEATED: 'The caller told the same story twice',
  FALSE_SALARY: 'The salary story is not true',
  ODD_SALE: 'A sale, but not a business account',
  SHARED_PHONE: 'Phone shared with another suspect',
  SIM_CHANGED: 'SIM changed in the last 7 days',
  TRACED_HERE: 'Another case traced money here',
  KNOWN_RECEIVERS: 'Money went to usual receivers',
  REAL_AGENT: 'Works like a real agent',
  SEMESTER_FEE: 'Fits the semester fee season',
  STEADY_BUSINESS: 'A business with steady activity',
  USUAL_INCOME: 'Income is normal for this shop',
}

export const signalName = (code: string) => NAMES[code] ?? words(code)
