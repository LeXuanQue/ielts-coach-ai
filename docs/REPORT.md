# IELTS Coach AI: an intelligent practice system for the IELTS exam

IT159 Artificial Intelligence, group project report. Team: LeXuanQue (leader), TriRvn, Ignacio.
Repository: https://github.com/LeXuanQue/ielts-coach-ai

<!-- Draft notes (delete before submission):
- Numbers below were produced on 11 Dec 2026 with the commands named next to them.
- Section 2.1 describes each application from its public product description. Before submission one
  team member should try each app and adjust the table to what they saw (add the date tried).
- The retrieval query set was drafted with an AI assistant; if a teammate rewrites it, re-run
  eval_retrieval --compare and replace the numbers in 4.4.
- Declare AI-tool use if the module rule asks for it.
- Check the length with: python -m ielts_coach.scripts.report_wordcount -->

## 1. Introduction

### 1.1 Overview

IELTS is an English exam used for university admission, visas and jobs. It tests four skills: Reading, Listening, Writing and Speaking. IELTS Coach AI is an application to practise all four, plus vocabulary, and to follow your progress. It uses three AI techniques: search by meaning, a large language model (LLM) that gives feedback, and speech recognition.

### 1.2 Problem statement

Reading and Listening are easy to practise alone, because the answers can be checked against a key. Writing and Speaking are harder. There is no single correct answer, and speech must first be turned into text. A tutor can help, but tutors cost money and are not always available. A general chatbot can also help, but it has no fixed marking rules and may point out mistakes that the learner did not make.

### 1.3 Why it is needed

Learners improve when they get feedback. Writing and Speaking are the skills where feedback is hardest to get. Our system gives immediate feedback on both, and exact scores on the other skills, in one place.

### 1.4 Scope

The system covers Reading, Listening, Vocabulary, Writing Task 2 and Speaking Parts 1 and 2. It does not cover Writing Task 1, Speaking Part 3, pronunciation scoring or user accounts.

### 1.5 Objectives

1. Offer five working functions in one application.
2. Score answers with fixed rules whenever there is an answer key.
3. Give feedback on Writing and Speaking using the IELTS criteria, always labelled as an estimate.
4. Let learners find texts by meaning, and measure how well this works.

### 1.6 Solution

The learner uses a web page connected to a server. The server searches the texts, scores the answers with rules, and asks an LLM for feedback on essays and spoken answers. Our code then checks the LLM's reply before showing it.

## 2. Related work

### 2.1 Existing applications

| Application | What it does | Strength | What is missing |
|---|---|---|---|
| Write & Improve (Cambridge) | Scores essays automatically | Immediate feedback | Only Writing |
| ELSA Speak | Checks pronunciation | Detailed pronunciation feedback | Little feedback on the content of the answer |
| Official IELTS practice materials | Practice tests with answer keys | Real exam format | No feedback on your own essay or speech |
| General chatbot (e.g. ChatGPT) | Answers any question | Flexible, explains well | No fixed marking rules, no progress tracking |

Table: Table 1. Existing applications

Practice tests are exact, but they cannot comment on an essay. AI tools can comment, but they usually focus on one skill or have no fixed rules. To our knowledge, none of these tools combines exact scoring and controlled AI feedback for all four skills.

### 2.2 Techniques

**Automatic essay scoring.** Older systems such as PEG (Page, 1966) and e-rater (Attali and Burstein, 2006) learn from many essays already scored by people. We do not have that data. An LLM can follow written marking criteria without training. Mizumoto and Eguchi (2023) found that this is useful to support human markers, but not to replace them. For this reason we call our scores estimates.

**Search by meaning.** Sentence-BERT (Reimers and Gurevych, 2019) turns sentences into numbers, called embeddings, so that similar meanings are close together. We use MiniLM (Wang et al., 2020), a small model that runs on a laptop. The alternative is BM25 (Robertson and Zaragoza, 2009), which compares words instead of meaning. It is simpler, but can fail when the learner uses different words. We tested both.

**Retrieval-augmented generation (RAG).** In RAG, a model uses retrieved texts to produce its answer (Lewis et al., 2020). We use the search part to find texts for the learner. The questions are also generated from a given text, not from the model's memory.

**Speech recognition.** Whisper (Radford et al., 2022) turns speech into text. We use faster-whisper, a faster version that runs on our own computer, so the audio is not sent to another company. The alternative is an online service.

### 2.3 Our contribution

Our project puts the four skills in one application, uses AI only where rules are not enough, and is clear about which scores are estimates. We do not claim to score better than existing tools.

## 3. Methodology

### 3.1 Architecture

![Figure 1. Architecture of IELTS Coach AI](img/architecture.png)

The system has three main parts. The learner sees a web interface made with Streamlit. The interface talks to a FastAPI server, which contains the logic. The server uses ChromaDB to search texts, SQLite to save results, faster-whisper for speech and an LLM for feedback.

### 3.2 Main idea

1. If there is an answer key, we use rules. They are exact and always give the same result.
2. If there is no answer key, we use an LLM with fixed criteria, and our code checks the reply and calculates the score.
3. An AI score is never shown as an official IELTS score.

### 3.3 Data

We use original content written for this project, not official IELTS material. There are 8 reading texts, 3 listening recordings with a computer voice, 15 writing prompts, 30 speaking prompts and 50 vocabulary words. A script checks that every item has the correct format.

### 3.4 Search

The search works in four steps:

1. Each text is divided into short parts, without cutting sentences.
2. MiniLM turns each part into an embedding.
3. The embeddings are saved in ChromaDB.
4. The learner's search is also turned into an embedding, and the closest parts are returned.

### 3.5 Questions and scoring

The LLM can create questions from a text. Each question must include a sentence from the text that proves the answer, except when the answer is "Not Given". If the sentence is not in the text, the question is rejected.

Answers are compared with the key. Capital letters, extra spaces and final punctuation do not matter. Spelling mistakes are marked wrong, as in the real exam, but the learner is told that the problem was the spelling.

### 3.6 Writing and Speaking feedback

![Figure 2. Writing and Speaking feedback process](img/writing-speaking-sequence.png)

For Speaking, the recording is first turned into text. The code also measures speed, pauses and filler words. Then, for both skills, the process is the same:

1. The text and the IELTS criteria are sent to the LLM.
2. The LLM returns a score and comments for each criterion, with quotes from the learner's text.
3. The code checks that the quotes are real. If something is wrong, it asks the LLM once more.
4. The code calculates the overall score, rounded to the nearest half band.

Writing uses the four IELTS criteria. Speaking uses three, because pronunciation cannot be judged from text.

## 4. Implementation and results

### 4.1 Tools

The project is written in Python. We used FastAPI for the server, Streamlit for the interface, ChromaDB and SQLite for storage, and MiniLM, faster-whisper and an LLM for the AI parts. The LLM can be Claude or another compatible model. Automatic tests run on GitHub when the code changes.

### 4.2 The five functions

| Function | What the learner does | How it is scored |
|---|---|---|
| Reading | Finds a text, reads it and answers questions | Rules |
| Listening | Plays a recording and answers questions | Rules |
| Vocabulary | Takes a short quiz | Rules |
| Writing | Writes an essay and gets feedback | LLM and code |
| Speaking | Records an answer and gets feedback | Speech recognition, LLM and code |

Table: Table 2. The five functions

All five functions are implemented. There is also a progress page, which shows the results by skill and how the Writing and Speaking estimates change over time. If the AI service fails, the learner sees an error message, not an invented score.

### 4.3 Software tests

On 11 December 2026 we ran all the automatic tests: 555 passed and 1 was skipped. One of them follows the complete demo, from Reading to Speaking. We also checked the format of all the content and found no errors.

In these tests, the LLM and the speech recognition are replaced by simple stand-ins. This shows that the software works, but not that the AI feedback is good. We have not yet tested Writing and Speaking with real models.

### 4.4 Search results

We tested the search with 32 queries on the 8 reading texts. We used two measures. Hit@3 is how often the correct text is in the first three results. MRR shows how close to first place the correct text is; 1.00 is perfect.

| Method | Hit@3 | MRR |
|---|---|---|
| Search by meaning (MiniLM) | 1.00 | 0.98 |
| Search by words (BM25) | 1.00 | 0.98 |

Table: Table 3. Search results, 11 December 2026

Both methods gave the same result. Search by meaning was better when the query used different words from the text. BM25 was better when two texts had similar topics. The test was easy, because there are only 8 texts. The queries were also written with an AI assistant, so the results may be too optimistic.

## 5. Evaluation and conclusion

### 5.1 Evaluation

| Objective | Result |
|---|---|
| 1. Five working functions | Implemented and passing the tests; Writing and Speaking not yet run with real models |
| 2. Scoring with rules | Met |
| 3. Writing and Speaking feedback | Partly met: it is implemented, but we did not measure its quality |
| 4. Search by meaning | Met: Hit@3 of 1.00, but no better than BM25 |

Table: Table 4. Objectives and results

The rules work well for the skills with an answer key. Search by meaning works, but with so few texts it has no clear advantage over a simple word search.

The main limits are that the AI scores have not been compared with real examiners, pronunciation is not scored, and there is little content. Speech recognition mistakes can also affect the feedback.

### 5.2 Conclusion

IELTS Coach AI brings the four IELTS skills and vocabulary together in one application. It uses rules when the answer is known and AI when it is not, and it tells the learner which scores are estimates. The next steps are to test Writing and Speaking with real models, compare the scores with human examiners, and add more content.

## References

- Attali, Y. and Burstein, J. (2006). Automated essay scoring with e-rater V.2. *Journal of Technology, Learning, and Assessment*, 4(3).
- Lewis, P. et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *NeurIPS*. arXiv:2005.11401.
- Mizumoto, A. and Eguchi, M. (2023). Exploring the potential of using an AI language model for automated essay scoring. *Research Methods in Applied Linguistics*, 2(2), 100050.
- Page, E. B. (1966). The imminence of grading essays by computer. *Phi Delta Kappan*, 47(5), 238–243.
- Radford, A. et al. (2022). Robust speech recognition via large-scale weak supervision. arXiv:2212.04356.
- Reimers, N. and Gurevych, I. (2019). Sentence-BERT: sentence embeddings using Siamese BERT-networks. *EMNLP*. arXiv:1908.10084.
- Robertson, S. and Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Wang, W. et al. (2020). MiniLM: deep self-attention distillation for task-agnostic compression of pre-trained transformers. *NeurIPS*. arXiv:2002.10957.
- Application websites: Write & Improve, https://writeandimprove.com; ELSA Speak, https://elsaspeak.com; IELTS, https://ielts.org
