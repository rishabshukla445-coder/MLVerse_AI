export interface VizInfo {
  id: string;
  title: string;
  description: string;
  lessonSlug: string;
  lessonSection: string;
}

export const visualizers: VizInfo[] = [
  {
    id: "linear-regression",
    title: "Linear Regression",
    description: "Drag points and watch the least-squares line, residuals and R² update.",
    lessonSlug: "simple-linear-regression",
    lessonSection: "machine-learning",
  },
  {
    id: "classification-threshold",
    title: "Classification Threshold",
    description: "Move the decision threshold and see the confusion matrix, precision and recall change.",
    lessonSlug: "classification-metrics",
    lessonSection: "machine-learning",
  },
  {
    id: "kmeans",
    title: "K-Means Clustering",
    description: "Step through assignment and centroid updates until the clusters converge.",
    lessonSlug: "k-means",
    lessonSection: "machine-learning",
  },
  {
    id: "gradient-descent",
    title: "Gradient Descent",
    description: "Change the learning rate and watch the loss decrease, crawl or diverge.",
    lessonSlug: "gradient-descent",
    lessonSection: "machine-learning",
  },
];