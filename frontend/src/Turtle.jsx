const LABELS = {
  neutral: "차분함",
  happy: "기쁨",
  angry: "화남",
  sad: "슬픔",
  curious: "궁금함",
  proud: "뿌듯함",
  shocked: "충격",
};

export default function Turtle({ expression = "neutral", size = 160 }) {
  const name = LABELS[expression] ? expression : "neutral";
  return (
    <figure className="turtle">
      <img key={name} src={`/turtle/${name}.png`} width={size} height={size} alt={`거부기 표정: ${LABELS[name]}`} />
      <figcaption>{LABELS[name]}</figcaption>
    </figure>
  );
}
