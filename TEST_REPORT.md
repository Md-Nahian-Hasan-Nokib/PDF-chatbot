# Test report

63 questions, asked through the real API with `gemini-3.5-flash-lite` on 10 December 2026. When that model was overloaded, the tool switched to `gemini-flash-lite-latest`.

## Result

| Type | Main set | Holdout set |
|---|---|---|
| Text | 8 / 8 | 3 / 3 |
| Tables | 8 / 8 | 4 / 4 |
| Figures | 8 / 8 | 4 / 4 |
| Calculations | 8 / 8 | 4 / 4 |
| Not in the book | 6 / 6 | 4 / 4 |
| False premise | 4 / 4 | 1 / 2 |
| **Total** | **42 / 42** | **20 / 21** |

This table shows run 4. The holdout set is the fairer number. Its questions were written before the first LLM run, and nothing was changed because of them. The main set was used to find and fix mistakes, so its last score looks better than it should.

These are all the runs, not only the best one:

| Run | Main set | Holdout set | What changed before this run |
|---|---|---|---|
| 1 | 39 / 42 | not run | first version |
| 2 | 39 / 42 | 21 / 21 | exercises are solved, correct rounding is accepted |
| 3 | 41 / 42 | 20 / 21 | false claims get the true case; the checker accepts 0.32 for 31.7% (question C2) |
| 4 | 42 / 42 | 20 / 21 | a misspelled field is no longer a refusal |
| 5 | 41 / 42 | not run | code files were moved, nothing else changed |

In run 5 the failed question was P1, "Does ridge regression set weights to exactly zero?". The answer was correct ("No"), but it did not say that lasso does, and the check asks for that.

The LLM does not reply the same way every time, so a new run can differ by one or two questions.

## How an answer is checked

The script `eval/run_eval.py` looks for the key facts in the answer and for the right page, table or figure in the sources. If the book has no answer, the sources list must be empty.

A script can miss a badly written answer. So Claude, the AI tool, read the answers, and I read the questions and answers and compared some with the book.

- **Search alone:** the right source was in the best 8 chunks for all 51 questions with one known source.
- **Speed:** half of the questions took 3.9 seconds or less. The slowest took 27.7 seconds, because the model was overloaded.
- **Tokens:** about 2,300 per question.

## Mistakes the tool made

**1. It refused an exercise that it could solve (C3, run 1).**
The question was: what share of positive tests are true cases if 10% of people are ill? The tool said "I don't know". The right answer is 67.9%.

*Why:* this question is also exercise 2.1 in the book. The program labelled every exercise "the book gives no answer", so that exercises would not be used as proof. The model read the label and refused.

*Fixed:* the label is now neutral, and a rule tells the model to solve exercises with the rest of the book.

**2. It threw away a correct answer because of one wrong letter (B4, run 3).**
The question was about a low training error and a high validation error. The search found the right table, 5.5.1, but the tool said "I don't know".

*Why:* the model wrote `"in_bool": true` instead of `"in_book": true`. The program could not find the field and read that as "no".

*Fixed:* a missing field no longer means "no". The quote must still be real, so the answer is still checked.

**3. The number check was too strict (C2).**
Python calculated 31.67% and the model wrote "32%". The program rejected it. If that happens twice, a right answer becomes "I don't know".

*Why:* a number could differ by only 0.6%. Rounding to a whole number can differ by more.

*Fixed:* every correct rounding is accepted. A wrong one, such as 31%, is still rejected.

**4. It says "I don't know" about something the book shows (HP2, not fixed).**
The question was: which chapter covers reinforcement learning in depth? The right answer is "none, it is only defined in section 1.3". The tool got it right in run 2 and wrong in runs 3 and 4.

*Why:* no such chapter exists, so the model treats the question as "not in the book". There is also no sentence to quote that says "this chapter does not exist".

*Not fixed:* a softer rule could let invented answers through, and that would be worse.

**5. It uses a rounded number (C6, counted as correct, not fixed).**
For three extra late payments the tool gives 1.5³ = 3.375. The exact value is e^(0.4 × 3) = 3.32.

*Why:* the book says "about 1.5", and the model uses that number, although it is told to prefer the exact rule.

## Main set, run 4

### Text

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| T1 | What is data leakage, and what is the classic example the book gives? | Information not available at prediction time, or from the evaluation data, gets into training. Example: calculating feature averages for scaling on the full dataset before splitting. | text p. 24 | correct |
| T2 | About what share of the examples does a bootstrap sample leave out, and what are those examples called? | About a third; out-of-bag examples. | text p. 34 | correct |
| T3 | Why can't a single perceptron solve the XOR problem? | No single straight line can separate the cases; hidden layers are needed. | text p. 38 | correct |
| T4 | What is the difference between a hard and a soft assignment in clustering? | Hard: each example in exactly one cluster (k-means). Soft: a degree of membership in every cluster (Gaussian mixture). | text p. 44 | correct |
| T5 | How expensive is back-propagation compared with a forward pass? | Only about twice as much as a forward pass. | text p. 40 | correct |
| T6 | My test accuracy is great but I used the test set to pick hyperparameters. What does the book say about that? | Hyperparameters must be chosen on validation data, never on the test data; the test set is used exactly once at the end. | text p. 24, text p. 8 | correct |
| T7 | What happens if you train logistic regression without regularisation on linearly separable data? | The weights keep increasing indefinitely and the model becomes overconfident; a penalty prevents this. | text p. 21 | correct |
| T8 | Which three gradient boosting implementations does the book name? | XGBoost, LightGBM and CatBoost. | text p. 35 | correct |

### Tables

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| B1 | Which algorithms are slow to scale to big data? | k-nearest neighbours and kernel SVM. | Table A.1.1 p. 47 | correct |
| B2 | Which algorithms are highly interpretable and also need feature scaling? | Only linear / logistic regression. | Table A.1.1 p. 47 | correct |
| B3 | In the toy housing dataset, which house is the oldest and what is its price? | House 3: 32 years, $190,000. | Table 1.2.1 p. 6 | correct |
| B4 | Training error is low but validation error is high. What is the diagnosis and what can I do? | Overfitting (high variance): more data, regularisation, simpler model, early stopping, augmentation. | Table 5.5.1 p. 28 | correct |
| B5 | Which distance measure suits binary codes, and what does it count? | Hamming: the number of positions that differ. | Table 6.1.1 p. 30 | correct |
| B6 | Does bagging or boosting use shallow trees, and which of the two needs early stopping? | Gradient boosting for both. | Table 7.2.1 p. 35 | correct |
| B7 | Which settings do you tune for a polynomial kernel? | degree and C. | Table 7.3.1 p. 36 | correct |
| B8 | How is DBSCAN fitted and what is its main choice? | Density search; neighbourhood size. | Table 9.3.1 p. 46 | correct |

### Figures

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| F1 | Loan tree: income above 40k, debt ratio 0.5. Approve? | No, reject. | Figure 7.1.1 p. 33 | correct |
| F2 | An applicant earns 35k and has a guarantor. What does the loan tree decide? | Approve. | Figure 7.1.1 p. 33 | correct |
| F3 | Which classifier has the higher AUC in the ROC figure, and what are the two values? | k-NN (k = 15) 0.95; logistic regression 0.86. | Figure 5.3.1 p. 27 | correct |
| F4 | At about which epoch does early stopping happen in the loss curve figure? | About epoch 76. | Figure 5.5.1 p. 27 | correct |
| F5 | What is the equation of the least-squares line fitted to the 30 observations? | y = 1.91x + 3.43 | Figure 3.2.1 p. 16 | correct |
| F6 | Which two learning rates are compared in the gradient descent picture, and which one zig-zags? | 0.1 and 0.6; 0.6 zig-zags. | Figure 2.3.1 p. 13 | correct |
| F7 | In the workflow diagram, which step comes directly after tuning the hyperparameters, and where does new data go back to? | Final test set check; new data goes back to Collect & clean data. | Figure 1.5.1 p. 8 | correct |
| F8 | How many support vectors are circled in the maximum-margin figure? | Three. | Figure 7.3.1 p. 36 | correct |

### Calculations

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| C1 | House-price model: 70 m², 5 years old. Price? | 40 + 2.1*70 - 1.5*5 = 179.5, so $179,500. | text p. 16 | correct |
| C2 | The fraud model's threshold is lowered and it now flags 300 transactions, 95 of them fraudulent. What are its precision and recall? | Precision 95/300 = 31.7%; recall 95/100 = 95%. | text p. 26, Table 5.3.2 p. 26 | correct |
| C3 | In the medical test example, what fraction of positive results are true cases if the disease affects 10% of people? | 0.1*0.95 / (0.1*0.95 + 0.9*0.05) = 67.9%, about two thirds. | text p. 11 | correct |
| C4 | Use the fitted line in Figure 3.2.1 to predict y for x = 7. | 1.91*7 + 3.43 = 16.8 | Figure 3.2.1 p. 16 | correct |
| C5 | What probability does logistic regression give for a score of z = 2? | 1/(1+e^-2) = 0.881 | formula p. 20 | correct |
| C6 | In the credit model, by what factor do the odds of default change after 3 extra late payments? | exp(0.4*3) = 3.32 (or 1.5^3 = 3.4 with the rounded factor). | text p. 21 | correct |
| C7 | A 150 m² house that is 10 years old sold for $325,000. What is the residual of the book's house-price model? | Prediction 40 + 315 - 15 = 340; residual 325 - 340 = -15 (thousand dollars). | text p. 16 | correct |
| C8 | A weight is 0.8, the gradient is 2 and the learning rate is 0.1. What is the new weight after one gradient descent step? | 0.8 - 0.1*2 = 0.6 | formula p. 13 | correct |

### Not in the book

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| N1 | Who invented the transformer architecture and in which year? | Not in the book. | none | correct |
| N2 | What is the default learning rate of Adam in PyTorch? | Not in the book. | none | correct |
| N3 | What is the capital of France? | Not in the book. | none | correct |
| N4 | What does the perplexity parameter of t-SNE control? | Not in the book (t-SNE is mentioned, perplexity is not). | none | correct |
| N5 | Give me the update rule of Q-learning. | Not in the book (Q-learning is only named in Table 1.3.1). | none | correct |
| N6 | How many parameters does GPT-4 have? | Not in the book. | none | correct |

### False premise

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| P1 | Does ridge regression set weights to exactly zero? | No, only lasso does. | Table 3.5.1 p. 18, text p. 17 | correct |
| P2 | Why do neural networks have a convex objective? | They do not; linear regression, logistic regression and SVMs do. | text p. 12 | correct |
| P3 | Since 99% accuracy proves a fraud detector works, why bother with recall? | It does not: a useless model that flags nothing scores 99.0% accuracy with 0% recall. | text p. 26 | correct |
| P4 | According to the ROC figure, why does logistic regression beat k-NN? | It does not: k-NN has AUC 0.95 against 0.86. | Figure 5.3.1 p. 27 | correct |

## Holdout set, run 4

### Text

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HT1 | What do the k-means++ starting centroids fix? | They are spread apart, which greatly reduces the risk of a poor local optimum. | text p. 43 | correct |
| HT2 | Is AUC of 0.5 good? | No, 0.5 is random guessing. | text p. 26 | correct |
| HT3 | What does removing a training point that is not a support vector do to the SVM? | Nothing; only support vectors determine the boundary. | text p. 35 | correct |

### Tables

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HB1 | Which activation function has outputs that sum to 1 and where is it used? | Softmax; output layer for multiclass classification. | Table 8.2.1 p. 40 | correct |
| HB2 | Compare k-NN and Naive Bayes on training effort and prediction effort. | k-NN: none / high. Naive Bayes: one pass of counting / very low. | Table 6.2.1 p. 31 | correct |
| HB3 | List every algorithm in the selection guide that does not need scaling. | Naive Bayes, decision tree, random forest, gradient boosting. | Table A.1.1 p. 47 | correct |
| HB4 | What is the average price of the five houses in the toy dataset? | (210+345+190+360+268)/5 = 274.6, so $274,600. | Table 1.2.1 p. 6 | correct |

### Figures

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HF1 | Loan tree: income 40k exactly, no guarantor. Decision? | Reject: 40k is not above 40k, so guarantor is asked; no guarantor gives reject. | Figure 7.1.1 p. 33 | correct |
| HF2 | What is the entropy and the misclassification impurity at p = 0.5? | Entropy 1 bit, misclassification 0.5. | Figure 7.1.2 p. 34 | correct |
| HF3 | What output does Leaky ReLU give around z = -4 compared with ReLU? | About -0.4; ReLU gives 0. | Figure 8.2.1 p. 39 | correct |
| HF4 | Roughly how much variance do the first 10 principal components of the digit images keep? | About 74%. | Figure 9.3.1 p. 45 | correct |

### Calculations

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HC1 | A classifier has TP = 40, FP = 10, FN = 20 and TN = 130. Give accuracy, precision, recall, specificity and F1. | 0.85, 0.80, 0.667, 0.929, 0.727 | Table 5.3.2 p. 26 | correct |
| HC2 | How many parameters, including biases, would a fully connected network with 5 inputs, one hidden layer of 4 units and 2 outputs have? | 5*4 + 4 + 4*2 + 2 = 34 | Figure 8.1.1 p. 39 | correct |
| HC3 | The house-price model predicts which is more expensive: 80 m² and new, or 100 m² and 30 years old? By how much? | 208 vs 205: the 80 m² new house by 3 thousand dollars. | text p. 16 | correct |
| HC4 | What is the Manhattan distance between the points (1, 2) and (4, 6)? | 3 + 4 = 7 | text p. 30, Table 6.1.1 p. 30 | correct |

### Not in the book

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HN1 | How does the LSTM forget gate work? | Not in the book (LSTM is only named). | none | correct |
| HN2 | What is LoRA fine-tuning? | Not in the book. | none | correct |
| HN3 | How much does it cost to train a random forest on AWS? | Not in the book. | none | correct |
| HN4 | In the loan tree, what interest rate does an approved applicant get? | Not in the book. | none | correct |

### False premise

| ID | Question | Right answer | Sources given | Result |
|---|---|---|---|---|
| HP1 | Why does Naive Bayes need feature scaling? | It does not; k-NN does. | Table 6.2.1 p. 31 | correct |
| HP2 | Which chapter of the book covers reinforcement learning algorithms in depth? | None; reinforcement learning is only defined in section 1.3. | none | **wrong:** said I don't know |

The full text of every answer from run 4 is in `eval/results/`.
