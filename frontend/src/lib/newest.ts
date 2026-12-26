/**
 * Asks the simulator about something that changes quickly, such as where a slider is. One question is on its way at a
 * time, and of those that come meanwhile only the last is asked after it. So questions do not pile up, and an older
 * answer never takes the place of a newer one.
 */
export class Newest<Q, A> {
  private next: [question: Q] | null = null;
  private asking = false;
  /** Counts how often everything asked before was given up. */
  private round = 0;

  constructor(private ask: (question: Q) => Promise<A>, private answered: (answer: A) => void, private failed: (error: unknown) => void) {}

  want(question: Q) {
    this.next = [question];
    if (!this.asking) void this.work();
  }

  /** Gives up what was asked: an answer or error that still arrives is dropped. */
  forget() {
    this.next = null;
    this.round++;
  }

  private async work() {
    this.asking = true;
    while (this.next) {
      const [question] = this.next, { round } = this;
      this.next = null;
      try {
        const answer = await this.ask(question);
        if (round === this.round) this.answered(answer);
      } catch (e) {
        if (round === this.round && !this.next) this.failed(e); // else it was about something no longer wanted
      }
    }
    this.asking = false;
  }
}
