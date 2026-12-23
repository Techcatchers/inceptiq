// Running text with each request ID kept whole:
// "CR-1061" is `translate="no"` and never breaks at its hyphen, wherever the sentence wraps.
const ID = /(CR-\d+(?:'s)?)/;

export function WithIds({ text }: { text: string }) {
  return (
    <>
      {text.split(ID).map((part, i) =>
        i % 2 === 1 ? (
          <span key={i} translate="no" className="whitespace-nowrap">
            {part}
          </span>
        ) : (
          part
        ),
      )}
    </>
  );
}
