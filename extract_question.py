from bs4 import BeautifulSoup
import re


def extract_question_and_choices(html_file_path):
    """
    Extract question and choices from a CPE exam HTML file.

    Args:
        html_file_path: Path to the HTML file

    Returns:
        dict with 'question' and 'choices' keys
    """
    with open(html_file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')

    # Extract question text
    question_element = soup.find('h3', {'data-qa-label': 'course-player-quiz-question-text'})
    question_text = ""
    if question_element:
        # Get text from all <p> tags within the question
        paragraphs = question_element.find_all('p')
        question_text = ' '.join(p.get_text(strip=True) for p in paragraphs)

    # Extract choices
    choices = []
    choice_elements = soup.find_all('div', {'data-qa-label': 'course-player-quiz-option'})
    for choice in choice_elements:
        # Get the option value/id
        option_id = choice.get('data-qa-value', '')
        # Get the text from <p> tags within the choice
        p_tag = choice.find('p')
        choice_text = p_tag.get_text(strip=True) if p_tag else ""
        choices.append({
            'id': option_id,
            'text': choice_text
        })

    return {
        'question': question_text,
        'choices': choices
    }


def main():
    html_file = 'question_example.txt'

    result = extract_question_and_choices(html_file)

    print("=" * 60)
    print("EXTRACTED QUESTION AND CHOICES")
    print("=" * 60)
    print()
    print("QUESTION:")
    print(result['question'])
    print()
    print("CHOICES:")
    for i, choice in enumerate(result['choices'], 1):
        print(f"  {i}. {choice['text']}")
        print(f"     (ID: {choice['id']})")
    print()


if __name__ == '__main__':
    main()
