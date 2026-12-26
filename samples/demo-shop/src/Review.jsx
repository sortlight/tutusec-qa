export function Review({ review }) {
  return <div className="review" dangerouslySetInnerHTML={{ __html: review.body }} />;
}
